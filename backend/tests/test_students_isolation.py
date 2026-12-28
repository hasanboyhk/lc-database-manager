"""O'quvchilar (students) moduli uchun ko'p markazli izolyatsiya va ruxsat testlari.

Faqat sun'iy (fake) ma'lumotlar ishlatiladi.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.auth import AuthService, Role, User, UserAlreadyExistsError  # noqa: E402
from backend.app.auth.router import get_auth_service  # noqa: E402
from backend.app.students import (  # noqa: E402
    PostgresStudentRepository,
    Student,
    StudentService,
)
from backend.app.students.router import get_student_service  # noqa: E402
from backend.app.students.router import router as students_router  # noqa: E402
from backend.app.tenants import Tenant, TenantService  # noqa: E402
from backend.app.tenants.router import get_tenant_service  # noqa: E402

TEST_BASE_DOMAIN = "example.test"
TEST_SECRET_KEY = "synthetic-students-test-secret-key-32bytes"


class FakeTenantRepo:
    def __init__(self) -> None:
        self._by_id: dict[int, Tenant] = {}
        self._by_slug: dict[str, Tenant] = {}
        self._next_id = 1

    def create(self, slug: str, name: str) -> Tenant:
        tenant = Tenant(id=self._next_id, slug=slug, name=name, is_active=True)
        self._by_id[tenant.id] = tenant
        self._by_slug[tenant.slug] = tenant
        self._next_id += 1
        return tenant

    def get_by_slug(self, slug: str) -> Tenant | None:
        t = self._by_slug.get(slug)
        return t if t and t.is_active else None

    def get_by_id(self, tenant_id: int) -> Tenant | None:
        t = self._by_id.get(tenant_id)
        return t if t and t.is_active else None


class FakeUserRepo:
    def __init__(self) -> None:
        self._users: dict[int, User] = {}
        self._next_id = 1

    def create_user(
        self,
        *,
        markaz_id: int,
        username: str,
        password_hash: str,
        role: Role,
        email: str | None = None,
    ) -> User:
        for u in self._users.values():
            if u.markaz_id == markaz_id and u.username == username:
                raise UserAlreadyExistsError("mavjud")
        user = User(
            id=self._next_id,
            markaz_id=markaz_id,
            username=username,
            password_hash=password_hash,
            role=role,
            email=email,
            is_active=True,
        )
        self._users[user.id] = user
        self._next_id += 1
        return user

    def get_user_by_username(self, *, markaz_id: int, username: str) -> User | None:
        for u in self._users.values():
            if u.markaz_id == markaz_id and u.username == username:
                return u
        return None

    def get_user_by_id(self, *, markaz_id: int, user_id: int) -> User | None:
        u = self._users.get(user_id)
        if u is None or u.markaz_id != markaz_id:
            return None
        return u

    def list_users(self, *, markaz_id: int) -> list[User]:
        return [u for u in self._users.values() if u.markaz_id == markaz_id]

    def record_failed_login(self, *, markaz_id: int, user_id: int, max_attempts: int, locked_until):
        return self.get_user_by_id(markaz_id=markaz_id, user_id=user_id)

    def reset_failed_logins(self, *, markaz_id: int, user_id: int) -> None:
        return None


class FakeStudentRepo:
    """In-memory fake enforcing WHERE markaz_id = <joriy markaz> on every call."""

    def __init__(self) -> None:
        self._students: dict[int, Student] = {}
        self._next_id = 1

    def create(self, *, markaz_id: int, first_name: str, last_name: str, phone: str) -> Student:
        now = datetime.now(timezone.utc)
        student = Student(
            id=self._next_id,
            markaz_id=markaz_id,
            first_name=first_name,
            last_name=last_name,
            phone=phone,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self._students[student.id] = student
        self._next_id += 1
        return student

    def list_students(self, *, markaz_id: int, include_inactive: bool = False) -> list[Student]:
        return [
            s
            for s in self._students.values()
            if s.markaz_id == markaz_id and (include_inactive or s.is_active)
        ]

    def get_by_id(self, *, markaz_id: int, student_id: int) -> Student | None:
        s = self._students.get(student_id)
        if s is None or s.markaz_id != markaz_id:
            return None
        return s

    def update(
        self,
        *,
        markaz_id: int,
        student_id: int,
        first_name: str | None = None,
        last_name: str | None = None,
        phone: str | None = None,
        is_active: bool | None = None,
    ) -> Student | None:
        s = self.get_by_id(markaz_id=markaz_id, student_id=student_id)
        if s is None:
            return None
        updated = Student(
            id=s.id,
            markaz_id=s.markaz_id,
            first_name=first_name if first_name is not None else s.first_name,
            last_name=last_name if last_name is not None else s.last_name,
            phone=phone if phone is not None else s.phone,
            is_active=is_active if is_active is not None else s.is_active,
            created_at=s.created_at,
            updated_at=datetime.now(timezone.utc),
        )
        self._students[s.id] = updated
        return updated

    def soft_delete(self, *, markaz_id: int, student_id: int) -> bool:
        s = self.get_by_id(markaz_id=markaz_id, student_id=student_id)
        if s is None or not s.is_active:
            return False
        self._students[s.id] = Student(
            id=s.id,
            markaz_id=s.markaz_id,
            first_name=s.first_name,
            last_name=s.last_name,
            phone=s.phone,
            is_active=False,
            created_at=s.created_at,
            updated_at=datetime.now(timezone.utc),
        )
        return True


class RecordingCursor:
    def __init__(self, row=None, rows=None) -> None:
        self.calls: list[tuple[str, tuple]] = []
        self._row = row
        self._rows = rows if rows is not None else []

    def __enter__(self) -> "RecordingCursor":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    def execute(self, sql: str, params: tuple = ()) -> None:
        self.calls.append((sql, tuple(params)))

    def fetchone(self):
        return self._row

    def fetchall(self):
        return list(self._rows)


class RecordingConnection:
    def __init__(self, cursor: RecordingCursor) -> None:
        self._cursor = cursor
        self.committed = 0

    def cursor(self) -> RecordingCursor:
        return self._cursor

    def commit(self) -> None:
        self.committed += 1


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BASE_DOMAIN", TEST_BASE_DOMAIN)
    monkeypatch.setenv("SECRET_KEY", TEST_SECRET_KEY)
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")


@pytest.fixture
def test_ctx(env: None):
    tenant_service = TenantService(FakeTenantRepo())
    auth_service = AuthService(FakeUserRepo(), bcrypt_rounds=4)
    student_service = StudentService(FakeStudentRepo())

    tenant_a = tenant_service.create_tenant("markaz-a", "Markaz A (Test)")
    tenant_b = tenant_service.create_tenant("markaz-b", "Markaz B (Test)")

    admin_a = auth_service.register(
        markaz_id=tenant_a.id, username="admin_a", password="AdminPassA!123", role=Role.MARKAZ_ADMIN
    )
    teacher_a = auth_service.register(
        markaz_id=tenant_a.id, username="teacher_a", password="TeachPassA!123", role=Role.OQITUVCHI
    )
    student_user_a = auth_service.register(
        markaz_id=tenant_a.id, username="pupil_a", password="PupilPassA!123", role=Role.OQUVCHI
    )
    admin_b = auth_service.register(
        markaz_id=tenant_b.id, username="admin_b", password="AdminPassB!123", role=Role.MARKAZ_ADMIN
    )

    _, token_admin_a = auth_service.login(
        markaz_id=tenant_a.id, username=admin_a.username, password="AdminPassA!123"
    )
    _, token_teacher_a = auth_service.login(
        markaz_id=tenant_a.id, username=teacher_a.username, password="TeachPassA!123"
    )
    _, token_pupil_a = auth_service.login(
        markaz_id=tenant_a.id, username=student_user_a.username, password="PupilPassA!123"
    )
    _, token_admin_b = auth_service.login(
        markaz_id=tenant_b.id, username=admin_b.username, password="AdminPassB!123"
    )

    app = FastAPI()
    app.include_router(students_router)
    app.dependency_overrides[get_tenant_service] = lambda: tenant_service
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_student_service] = lambda: student_service

    return {
        "app": app,
        "tenant_a": tenant_a,
        "tenant_b": tenant_b,
        "token_admin_a": token_admin_a,
        "token_teacher_a": token_teacher_a,
        "token_pupil_a": token_pupil_a,
        "token_admin_b": token_admin_b,
    }


def _headers(slug: str, token: str | None = None, extra: dict[str, str] | None = None) -> dict[str, str]:
    h = {"Host": f"{slug}.{TEST_BASE_DOMAIN}"}
    if token is not None:
        h["Cookie"] = f"osson_session={token}"
    if extra:
        h.update(extra)
    return h


def test_unauthenticated_requests_return_401(test_ctx) -> None:
    with TestClient(test_ctx["app"]) as client:
        assert client.get("/students", headers=_headers("markaz-a")).status_code == 401
        assert (
            client.post(
                "/students",
                headers=_headers("markaz-a"),
                json={"first_name": "Ali", "last_name": "Testov", "phone": "+998901112233"},
            ).status_code
            == 401
        )
        assert client.get("/students/1", headers=_headers("markaz-a")).status_code == 401
        assert (
            client.patch(
                "/students/1",
                headers=_headers("markaz-a"),
                json={"first_name": "Vali"},
            ).status_code
            == 401
        )
        assert client.delete("/students/1", headers=_headers("markaz-a")).status_code == 401


def test_tenant_isolation_and_fake_markaz_id_ignored(test_ctx) -> None:
    tenant_a = test_ctx["tenant_a"]
    tenant_b = test_ctx["tenant_b"]
    tok_a = test_ctx["token_admin_a"]
    tok_b = test_ctx["token_admin_b"]

    with TestClient(test_ctx["app"]) as client:
        # Markaz A creates a student while sending fake markaz_id of Markaz B
        res_a = client.post(
            f"/students?markaz_id={tenant_b.id}",
            headers=_headers("markaz-a", tok_a, {"X-Markaz-Id": str(tenant_b.id)}),
            json={
                "first_name": "SyntheticA",
                "last_name": "StudentA",
                "phone": "+99890 123-45-67",
                "markaz_id": tenant_b.id,
            },
        )
        assert res_a.status_code == 201
        body_a = res_a.json()
        assert body_a["markaz_id"] == tenant_a.id
        assert body_a["phone"] == "+998901234567"
        assert "password" not in body_a
        assert "password_hash" not in body_a
        assert "secret" not in body_a
        student_a_id = body_a["id"]

        # Markaz B creates its own student
        res_b = client.post(
            "/students",
            headers=_headers("markaz-b", tok_b),
            json={
                "first_name": "SyntheticB",
                "last_name": "StudentB",
                "phone": "+998909876543",
            },
        )
        assert res_b.status_code == 201
        student_b_id = res_b.json()["id"]

        # Markaz A lists only Markaz A students (even with fake query markaz_id=B)
        list_a = client.get(
            f"/students?markaz_id={tenant_b.id}",
            headers=_headers("markaz-a", tok_a),
        )
        assert list_a.status_code == 200
        assert [s["id"] for s in list_a.json()] == [student_a_id]
        assert all(s["markaz_id"] == tenant_a.id for s in list_a.json())

        # Markaz A cannot get, update, or delete Markaz B student by ID
        assert (
            client.get(f"/students/{student_b_id}", headers=_headers("markaz-a", tok_a)).status_code
            == 404
        )
        assert (
            client.patch(
                f"/students/{student_b_id}",
                headers=_headers("markaz-a", tok_a),
                json={"first_name": "Hacked", "markaz_id": tenant_b.id},
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/students/{student_b_id}",
                headers=_headers("markaz-a", tok_a),
            ).status_code
            == 404
        )

        # Markaz A session presented on Markaz B Host -> 403
        assert (
            client.get("/students", headers=_headers("markaz-b", tok_a)).status_code == 403
        )
        assert (
            client.get(f"/students/{student_b_id}", headers=_headers("markaz-b", tok_a)).status_code
            == 403
        )

        # Markaz A can update and soft-delete its own student
        upd = client.patch(
            f"/students/{student_a_id}",
            headers=_headers("markaz-a", tok_a),
            json={"first_name": "UpdatedA"},
        )
        assert upd.status_code == 200
        assert upd.json()["first_name"] == "UpdatedA"

        deleted = client.delete(
            f"/students/{student_a_id}",
            headers=_headers("markaz-a", tok_a),
        )
        assert deleted.status_code == 204

        # Soft-deleted student is hidden from default list, visible with include_inactive=true
        assert client.get("/students", headers=_headers("markaz-a", tok_a)).json() == []
        inactive_list = client.get(
            "/students?include_inactive=true",
            headers=_headers("markaz-a", tok_a),
        )
        assert len(inactive_list.json()) == 1
        assert inactive_list.json()[0]["is_active"] is False


def test_role_permissions_for_students(test_ctx) -> None:
    tok_admin = test_ctx["token_admin_a"]
    tok_teacher = test_ctx["token_teacher_a"]
    tok_pupil = test_ctx["token_pupil_a"]

    with TestClient(test_ctx["app"]) as client:
        created = client.post(
            "/students",
            headers=_headers("markaz-a", tok_admin),
            json={"first_name": "TestOne", "last_name": "Demo", "phone": "+998901111111"},
        )
        assert created.status_code == 201
        sid = created.json()["id"]

        # oqituvchi can read students, cannot create/update/delete
        assert client.get("/students", headers=_headers("markaz-a", tok_teacher)).status_code == 200
        assert (
            client.get(f"/students/{sid}", headers=_headers("markaz-a", tok_teacher)).status_code
            == 200
        )
        assert (
            client.post(
                "/students",
                headers=_headers("markaz-a", tok_teacher),
                json={"first_name": "X", "last_name": "Y", "phone": "+998902222222"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/students/{sid}",
                headers=_headers("markaz-a", tok_teacher),
                json={"first_name": "Nope"},
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/students/{sid}",
                headers=_headers("markaz-a", tok_teacher),
            ).status_code
            == 403
        )

        # oquvchi cannot access other students' records
        assert client.get("/students", headers=_headers("markaz-a", tok_pupil)).status_code == 403
        assert (
            client.get(f"/students/{sid}", headers=_headers("markaz-a", tok_pupil)).status_code
            == 403
        )


def test_validation_and_sql_injection_treated_as_plain_data(test_ctx) -> None:
    tok_admin = test_ctx["token_admin_a"]
    sqli_name = "Robert'); DROP TABLE students; --"

    with TestClient(test_ctx["app"]) as client:
        # Empty / whitespace name rejected
        assert (
            client.post(
                "/students",
                headers=_headers("markaz-a", tok_admin),
                json={"first_name": "   ", "last_name": "Test", "phone": "+998901234567"},
            ).status_code
            == 422
        )
        # Invalid phone rejected
        assert (
            client.post(
                "/students",
                headers=_headers("markaz-a", tok_admin),
                json={"first_name": "Test", "last_name": "User", "phone": "abc123"},
            ).status_code
            == 422
        )
        # Malicious SQL text accepted as plain data string
        res = client.post(
            "/students",
            headers=_headers("markaz-a", tok_admin),
            json={"first_name": sqli_name, "last_name": "Plain", "phone": "+998905556677"},
        )
        assert res.status_code == 201
        assert res.json()["first_name"] == sqli_name


def test_postgres_student_repository_mock_cursor_sql_params() -> None:
    sample_row = (
        5,
        11,
        "TestName",
        "TestSurname",
        "+998901234567",
        True,
        None,
        None,
    )
    sqli_payload = "x'; DROP TABLE students; --"

    # create
    cur = RecordingCursor(row=sample_row)
    conn = RecordingConnection(cur)
    repo = PostgresStudentRepository(conn)
    repo.create(
        markaz_id=11,
        first_name=sqli_payload,
        last_name="TestSurname",
        phone="+998901234567",
    )
    sql, params = cur.calls[0]
    assert "INSERT INTO students" in sql
    assert "%s" in sql
    assert sqli_payload not in sql
    assert params == (11, sqli_payload, "TestSurname", "+998901234567")
    assert conn.committed == 1

    # list_students (active only)
    cur = RecordingCursor(rows=[sample_row])
    repo = PostgresStudentRepository(RecordingConnection(cur))
    repo.list_students(markaz_id=11)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND is_active = TRUE" in sql
    assert params == (11,)

    # list_students (include inactive)
    cur = RecordingCursor(rows=[sample_row])
    repo = PostgresStudentRepository(RecordingConnection(cur))
    repo.list_students(markaz_id=11, include_inactive=True)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s" in sql
    assert params == (11,)

    # get_by_id
    cur = RecordingCursor(row=sample_row)
    repo = PostgresStudentRepository(RecordingConnection(cur))
    repo.get_by_id(markaz_id=11, student_id=5)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s" in sql
    assert params == (11, 5)

    # update
    cur = RecordingCursor(row=sample_row)
    conn = RecordingConnection(cur)
    repo = PostgresStudentRepository(conn)
    repo.update(markaz_id=11, student_id=5, first_name=sqli_payload)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s" in sql
    assert sqli_payload not in sql
    assert params == (sqli_payload, None, None, None, 11, 5)
    assert conn.committed == 1

    # soft_delete
    cur = RecordingCursor(row=(5,))
    conn = RecordingConnection(cur)
    repo = PostgresStudentRepository(conn)
    assert repo.soft_delete(markaz_id=11, student_id=5) is True
    sql, params = cur.calls[0]
    assert "SET is_active = FALSE" in sql
    assert "WHERE markaz_id = %s AND id = %s AND is_active = TRUE" in sql
    assert params == (11, 5)
    assert conn.committed == 1
