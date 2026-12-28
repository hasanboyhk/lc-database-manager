"""Guruhlar (groups) moduli uchun ko'p markazli izolyatsiya va ruxsat testlari.

Faqat sun'iy (fake) ma'lumotlar ishlatiladi.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.auth import Role  # noqa: E402
from backend.app.groups import PostgresGroupRepository  # noqa: E402
from backend.app.main import create_app, get_db_connection  # noqa: E402

TEST_BASE_DOMAIN = "example.test"
TEST_SECRET_KEY = "synthetic-groups-test-secret-key-32bytes"


class ASGIClient:
    """Thin sync wrapper around httpx.ASGITransport (avoids Starlette TestClient hangs)."""

    def __init__(self, app: FastAPI) -> None:
        self._app = app

    def __enter__(self) -> "ASGIClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _send() -> httpx.Response:
            transport = httpx.ASGITransport(app=self._app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                return await client.request(method, url, **kwargs)

        return asyncio.run(_send())

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def patch(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)


class RecordingCursor:
    def __init__(self, row=None, rows=None, seq_rows=None) -> None:
        self.calls: list[tuple[str, tuple]] = []
        self._row = row
        self._rows = rows if rows is not None else []
        self._seq_rows = list(seq_rows) if seq_rows is not None else None

    def __enter__(self) -> "RecordingCursor":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    def execute(self, sql: str, params: tuple = ()) -> None:
        self.calls.append((sql, tuple(params)))

    def fetchone(self):
        if self._seq_rows is not None:
            return self._seq_rows.pop(0) if self._seq_rows else None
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


class InMemoryPostgresCursor:
    """Fake PostgreSQL cursor enforcing markaz_id and composite FK semantics."""

    def __init__(self, db: "InMemoryPostgresConnection") -> None:
        self._db = db
        self._row = None
        self._rows: list[tuple] = []

    def __enter__(self) -> "InMemoryPostgresCursor":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    def execute(self, sql: str, params: tuple = ()) -> None:
        n = " ".join(sql.split())
        self._row = None
        self._rows = []

        if n.startswith("INSERT INTO tenants"):
            slug, name = params
            now = datetime.now(timezone.utc)
            tid = self._db.next_tenant_id
            self._db.next_tenant_id += 1
            row = (tid, slug, name, True, now, now)
            self._db.tenants[tid] = row
            self._row = row
        elif "FROM tenants WHERE slug = %s AND is_active = TRUE" in n:
            self._row = next(
                (r for r in self._db.tenants.values() if r[1] == params[0] and r[3]),
                None,
            )
        elif "FROM tenants WHERE id = %s AND is_active = TRUE" in n:
            r = self._db.tenants.get(params[0])
            self._row = r if r and r[3] else None
        elif n.startswith("INSERT INTO users"):
            markaz_id, username, email, password_hash, role = params
            now = datetime.now(timezone.utc)
            uid = self._db.next_user_id
            self._db.next_user_id += 1
            row = (uid, markaz_id, username, password_hash, role, email, 0, None, True, now, now)
            self._db.users[uid] = row
            self._row = row
        elif "FROM users WHERE markaz_id = %s AND username = %s" in n:
            markaz_id, username = params
            self._row = next(
                (r for r in self._db.users.values() if r[1] == markaz_id and r[2] == username),
                None,
            )
        elif "FROM users WHERE markaz_id = %s AND id = %s" in n:
            markaz_id, uid = params
            r = self._db.users.get(uid)
            self._row = r if r and r[1] == markaz_id else None
        elif n.startswith("INSERT INTO students"):
            markaz_id, first_name, last_name, phone = params
            now = datetime.now(timezone.utc)
            sid = self._db.next_student_id
            self._db.next_student_id += 1
            row = (sid, markaz_id, first_name, last_name, phone, True, now, now)
            self._db.students[sid] = row
            self._row = row
        elif "SELECT id FROM students WHERE markaz_id = %s AND id = %s AND is_active = TRUE" in n:
            markaz_id, sid = params
            r = self._db.students.get(sid)
            self._row = (sid,) if r and r[1] == markaz_id and r[5] else None
        elif "SELECT first_name, last_name, phone, is_active FROM students WHERE markaz_id = %s AND id = %s" in n:
            markaz_id, sid = params
            r = self._db.students.get(sid)
            self._row = (r[2], r[3], r[4], r[5]) if r and r[1] == markaz_id else None
        elif n.startswith("INSERT INTO groups"):
            markaz_id, name, description = params
            now = datetime.now(timezone.utc)
            gid = self._db.next_group_id
            self._db.next_group_id += 1
            row = (gid, markaz_id, name, description, True, now, now)
            self._db.groups[gid] = row
            self._row = row
        elif "FROM groups WHERE markaz_id = %s AND is_active = TRUE" in n:
            self._rows = [r for r in self._db.groups.values() if r[1] == params[0] and r[4]]
        elif "FROM groups WHERE markaz_id = %s ORDER BY id ASC" in n:
            self._rows = [r for r in self._db.groups.values() if r[1] == params[0]]
        elif "FROM groups WHERE markaz_id = %s AND id = %s" in n:
            markaz_id, gid = params
            r = self._db.groups.get(gid)
            self._row = r if r and r[1] == markaz_id else None
        elif n.startswith("UPDATE groups SET name = COALESCE"):
            name, description, is_active, markaz_id, gid = params
            r = self._db.groups.get(gid)
            if r and r[1] == markaz_id:
                updated = (
                    r[0],
                    r[1],
                    name if name is not None else r[2],
                    description if description is not None else r[3],
                    is_active if is_active is not None else r[4],
                    r[5],
                    datetime.now(timezone.utc),
                )
                self._db.groups[gid] = updated
                self._row = updated
        elif n.startswith("UPDATE groups SET is_active = FALSE"):
            markaz_id, gid = params
            r = self._db.groups.get(gid)
            if r and r[1] == markaz_id and r[4]:
                self._db.groups[gid] = (
                    r[0], r[1], r[2], r[3], False, r[5], datetime.now(timezone.utc)
                )
                self._row = (gid,)
        elif n.startswith("INSERT INTO group_students"):
            markaz_id, gid, sid = params
            key = (markaz_id, gid, sid)
            g = self._db.groups.get(gid)
            s = self._db.students.get(sid)
            if not g or g[1] != markaz_id or not s or s[1] != markaz_id:
                raise RuntimeError("Composite FK violation: cross-tenant link blocked")
            if key in self._db.group_students:
                class UniqueViolation(Exception):
                    pass

                raise UniqueViolation("duplicate membership")
            now = datetime.now(timezone.utc)
            self._db.group_students[key] = now
            self._row = (markaz_id, gid, sid, now)
        elif n.startswith("DELETE FROM group_students"):
            markaz_id, gid, sid = params
            key = (markaz_id, gid, sid)
            if key in self._db.group_students:
                del self._db.group_students[key]
                self._row = (sid,)
        elif "FROM group_students gs INNER JOIN students s" in n:
            markaz_id, gid = params
            rows = []
            for (m_id, g_id, s_id), joined_at in self._db.group_students.items():
                if m_id == markaz_id and g_id == gid:
                    s = self._db.students.get(s_id)
                    if s and s[1] == markaz_id:
                        rows.append((m_id, g_id, s_id, s[2], s[3], s[4], s[5], joined_at))
            self._rows = rows
        elif n.startswith("INSERT INTO payments"):
            markaz_id, sid, amount, currency, paid_at, status_val, note = params
            s = self._db.students.get(sid)
            if not s or s[1] != markaz_id:
                raise RuntimeError("Composite FK violation: cross-tenant payment blocked")
            now = datetime.now(timezone.utc)
            pid = self._db.next_payment_id
            self._db.next_payment_id += 1
            row = (pid, markaz_id, sid, amount, currency, paid_at, status_val, note, now, now)
            self._db.payments[pid] = row
            self._row = row
        elif "FROM payments WHERE markaz_id = %s" in n:
            markaz_id = params[0]
            rows = [r for r in self._db.payments.values() if r[1] == markaz_id]
            idx = 1
            if "AND id = %s" in n:
                pid = params[idx]
                idx += 1
                self._row = next((r for r in rows if r[0] == pid), None)
            else:
                if "AND student_id = %s" in n:
                    sid = params[idx]
                    idx += 1
                    rows = [r for r in rows if r[2] == sid]
                if "AND status = %s" in n:
                    st = params[idx]
                    idx += 1
                    rows = [r for r in rows if r[6] == st]
                elif "status <> 'cancelled'" in n:
                    rows = [r for r in rows if r[6] != "cancelled"]
                self._rows = rows
        elif n.startswith("UPDATE payments SET amount = COALESCE"):
            amount, currency, paid_at, status_val, note, markaz_id, pid = params
            r = self._db.payments.get(pid)
            if r and r[1] == markaz_id:
                updated = (
                    r[0],
                    r[1],
                    r[2],
                    amount if amount is not None else r[3],
                    currency if currency is not None else r[4],
                    paid_at if paid_at is not None else r[5],
                    status_val if status_val is not None else r[6],
                    note if note is not None else r[7],
                    r[8],
                    datetime.now(timezone.utc),
                )
                self._db.payments[pid] = updated
                self._row = updated
        elif n.startswith("UPDATE payments SET status = 'cancelled'"):
            markaz_id, pid = params
            r = self._db.payments.get(pid)
            if r and r[1] == markaz_id and r[6] != "cancelled":
                self._db.payments[pid] = (
                    r[0], r[1], r[2], r[3], r[4], r[5], "cancelled", r[7], r[8], datetime.now(timezone.utc)
                )
                self._row = (pid,)
        else:
            raise AssertionError(f"Unexpected SQL in fake DB: {n}")

    def fetchone(self):
        return self._row

    def fetchall(self):
        return list(self._rows)


class InMemoryPostgresConnection:
    def __init__(self) -> None:
        self.tenants: dict[int, tuple] = {}
        self.users: dict[int, tuple] = {}
        self.students: dict[int, tuple] = {}
        self.groups: dict[int, tuple] = {}
        self.group_students: dict[tuple[int, int, int], datetime] = {}
        self.payments: dict[int, tuple] = {}
        self.next_tenant_id = 1
        self.next_user_id = 1
        self.next_student_id = 1
        self.next_group_id = 1
        self.next_payment_id = 1

    def cursor(self) -> InMemoryPostgresCursor:
        return InMemoryPostgresCursor(self)

    def commit(self) -> None:
        return None


def _headers(slug: str, token: str | None = None, extra: dict[str, str] | None = None) -> dict[str, str]:
    h = {"Host": f"{slug}.{TEST_BASE_DOMAIN}"}
    if token is not None:
        h["Cookie"] = f"osson_session={token}"
    if extra:
        h.update(extra)
    return h


@pytest.fixture
def prod_ctx(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BASE_DOMAIN", TEST_BASE_DOMAIN)
    monkeypatch.setenv("SECRET_KEY", TEST_SECRET_KEY)
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    monkeypatch.setenv("BCRYPT_ROUNDS", "4")

    db = InMemoryPostgresConnection()
    app = create_app()
    app.dependency_overrides[get_db_connection] = lambda: (yield db)

    from backend.app.auth.password import hash_password

    with ASGIClient(app) as client:
        reg_a = client.post(
            "/auth/register",
            headers={"Host": TEST_BASE_DOMAIN},
            json={
                "slug": "alpha",
                "tenant_name": "Alpha LC",
                "username": "admin_a",
                "password": "AdminPasswordA!1",
            },
        )
        assert reg_a.status_code == 201
        tid_a = reg_a.json()["tenant"]["id"]

        reg_b = client.post(
            "/auth/register",
            headers={"Host": TEST_BASE_DOMAIN},
            json={
                "slug": "beta",
                "tenant_name": "Beta LC",
                "username": "admin_b",
                "password": "AdminPasswordB!1",
            },
        )
        assert reg_b.status_code == 201
        tid_b = reg_b.json()["tenant"]["id"]

        # Seed teacher & student role users in Markaz A directly in fake DB
        now = datetime.now(timezone.utc)
        db.users[db.next_user_id] = (
            db.next_user_id,
            tid_a,
            "teacher_a",
            hash_password("TeacherPassA!1", rounds=4),
            Role.OQITUVCHI.value,
            None,
            0,
            None,
            True,
            now,
            now,
        )
        db.next_user_id += 1
        db.users[db.next_user_id] = (
            db.next_user_id,
            tid_a,
            "pupil_a",
            hash_password("PupilPassA!1", rounds=4),
            Role.OQUVCHI.value,
            None,
            0,
            None,
            True,
            now,
            now,
        )
        db.next_user_id += 1

        def _login(slug: str, username: str, password: str) -> str:
            r = client.post(
                "/auth/login",
                headers=_headers(slug),
                json={"username": username, "password": password},
            )
            assert r.status_code == 200
            return r.cookies["osson_session"]

        return {
            "app": app,
            "tid_a": tid_a,
            "tid_b": tid_b,
            "tok_admin_a": _login("alpha", "admin_a", "AdminPasswordA!1"),
            "tok_teacher_a": _login("alpha", "teacher_a", "TeacherPassA!1"),
            "tok_pupil_a": _login("alpha", "pupil_a", "PupilPassA!1"),
            "tok_admin_b": _login("beta", "admin_b", "AdminPasswordB!1"),
        }


def test_groups_unauthenticated_return_401(prod_ctx) -> None:
    with ASGIClient(prod_ctx["app"]) as client:
        assert client.get("/groups", headers=_headers("alpha")).status_code == 401
        assert client.post("/groups", headers=_headers("alpha"), json={"name": "G1"}).status_code == 401
        assert client.get("/groups/1", headers=_headers("alpha")).status_code == 401
        assert client.patch("/groups/1", headers=_headers("alpha"), json={"name": "G2"}).status_code == 401
        assert client.delete("/groups/1", headers=_headers("alpha")).status_code == 401
        assert client.post("/groups/1/students/1", headers=_headers("alpha")).status_code == 401
        assert client.delete("/groups/1/students/1", headers=_headers("alpha")).status_code == 401
        assert client.get("/groups/1/students", headers=_headers("alpha")).status_code == 401


def test_groups_tenant_isolation_and_cross_tenant_enrollment_blocked(prod_ctx) -> None:
    tid_a = prod_ctx["tid_a"]
    tid_b = prod_ctx["tid_b"]
    tok_a = prod_ctx["tok_admin_a"]
    tok_b = prod_ctx["tok_admin_b"]

    with ASGIClient(prod_ctx["app"]) as client:
        # Create students in A and B
        st_a = client.post(
            "/students",
            headers=_headers("alpha", tok_a),
            json={"first_name": "Ali", "last_name": "Alpha", "phone": "+998901112233"},
        )
        assert st_a.status_code == 201
        student_a_id = st_a.json()["id"]

        st_b = client.post(
            "/students",
            headers=_headers("beta", tok_b),
            json={"first_name": "Vali", "last_name": "Beta", "phone": "+998904445566"},
        )
        assert st_b.status_code == 201
        student_b_id = st_b.json()["id"]

        # Create group in A with fake markaz_id in body, query, and header
        gr_a = client.post(
            f"/groups?markaz_id={tid_b}",
            headers=_headers("alpha", tok_a, {"X-Markaz-Id": str(tid_b)}),
            json={"name": "English A1", "description": "Morning", "markaz_id": tid_b},
        )
        assert gr_a.status_code == 201
        assert gr_a.json()["markaz_id"] == tid_a
        group_a_id = gr_a.json()["id"]

        gr_b = client.post(
            "/groups",
            headers=_headers("beta", tok_b),
            json={"name": "Math B1"},
        )
        assert gr_b.status_code == 201
        group_b_id = gr_b.json()["id"]

        # Markaz A sees only its own groups (even with fake query markaz_id=B)
        list_a = client.get(f"/groups?markaz_id={tid_b}", headers=_headers("alpha", tok_a))
        assert list_a.status_code == 200
        assert [g["id"] for g in list_a.json()] == [group_a_id]

        # Markaz A cannot read/update/delete Markaz B group by ID -> 404
        assert client.get(f"/groups/{group_b_id}", headers=_headers("alpha", tok_a)).status_code == 404
        assert (
            client.patch(
                f"/groups/{group_b_id}",
                headers=_headers("alpha", tok_a),
                json={"name": "Hacked"},
            ).status_code
            == 404
        )
        assert client.delete(f"/groups/{group_b_id}", headers=_headers("alpha", tok_a)).status_code == 404

        # Markaz A session on Markaz B Host -> 403
        assert client.get("/groups", headers=_headers("beta", tok_a)).status_code == 403
        assert client.get(f"/groups/{group_b_id}", headers=_headers("beta", tok_a)).status_code == 403

        # Cross-tenant enrollment blocked: Markaz A group CANNOT accept Markaz B student -> 404
        cross_enroll = client.post(
            f"/groups/{group_a_id}/students/{student_b_id}",
            headers=_headers("alpha", tok_a),
        )
        assert cross_enroll.status_code == 404

        # Same-tenant enrollment works
        enroll = client.post(
            f"/groups/{group_a_id}/students/{student_a_id}",
            headers=_headers("alpha", tok_a),
        )
        assert enroll.status_code == 201
        assert enroll.json()["markaz_id"] == tid_a
        assert enroll.json()["student_id"] == student_a_id

        # Duplicate enrollment -> 409
        dup = client.post(
            f"/groups/{group_a_id}/students/{student_a_id}",
            headers=_headers("alpha", tok_a),
        )
        assert dup.status_code == 409

        # List group students
        members = client.get(
            f"/groups/{group_a_id}/students",
            headers=_headers("alpha", tok_a),
        )
        assert members.status_code == 200
        assert [m["student_id"] for m in members.json()] == [student_a_id]

        # Remove student from group
        rem = client.delete(
            f"/groups/{group_a_id}/students/{student_a_id}",
            headers=_headers("alpha", tok_a),
        )
        assert rem.status_code == 204
        assert (
            client.get(f"/groups/{group_a_id}/students", headers=_headers("alpha", tok_a)).json()
            == []
        )

        # Update and soft-delete group
        upd = client.patch(
            f"/groups/{group_a_id}",
            headers=_headers("alpha", tok_a),
            json={"name": "English A2"},
        )
        assert upd.status_code == 200
        assert upd.json()["name"] == "English A2"
        assert client.delete(f"/groups/{group_a_id}", headers=_headers("alpha", tok_a)).status_code == 204
        assert client.get("/groups", headers=_headers("alpha", tok_a)).json() == []


def test_groups_role_permissions_and_validation(prod_ctx) -> None:
    tok_admin = prod_ctx["tok_admin_a"]
    tok_teacher = prod_ctx["tok_teacher_a"]
    tok_pupil = prod_ctx["tok_pupil_a"]
    sqli_name = "Python'); DROP TABLE groups; --"

    with ASGIClient(prod_ctx["app"]) as client:
        # Validation: empty name rejected
        assert (
            client.post("/groups", headers=_headers("alpha", tok_admin), json={"name": "   "}).status_code
            == 422
        )

        # SQL injection text accepted as plain string
        created = client.post(
            "/groups",
            headers=_headers("alpha", tok_admin),
            json={"name": sqli_name, "description": "Plain text"},
        )
        assert created.status_code == 201
        assert created.json()["name"] == sqli_name
        gid = created.json()["id"]

        st = client.post(
            "/students",
            headers=_headers("alpha", tok_admin),
            json={"first_name": "Demo", "last_name": "One", "phone": "+998907778899"},
        )
        sid = st.json()["id"]

        # oqituvchi: read allowed, write forbidden
        assert client.get("/groups", headers=_headers("alpha", tok_teacher)).status_code == 200
        assert client.get(f"/groups/{gid}", headers=_headers("alpha", tok_teacher)).status_code == 200
        assert client.get(f"/groups/{gid}/students", headers=_headers("alpha", tok_teacher)).status_code == 200
        assert client.post("/groups", headers=_headers("alpha", tok_teacher), json={"name": "T"}).status_code == 403
        assert client.patch(f"/groups/{gid}", headers=_headers("alpha", tok_teacher), json={"name": "T"}).status_code == 403
        assert client.delete(f"/groups/{gid}", headers=_headers("alpha", tok_teacher)).status_code == 403
        assert client.post(f"/groups/{gid}/students/{sid}", headers=_headers("alpha", tok_teacher)).status_code == 403
        assert client.delete(f"/groups/{gid}/students/{sid}", headers=_headers("alpha", tok_teacher)).status_code == 403

        # oquvchi: forbidden on all group endpoints
        assert client.get("/groups", headers=_headers("alpha", tok_pupil)).status_code == 403
        assert client.get(f"/groups/{gid}", headers=_headers("alpha", tok_pupil)).status_code == 403
        assert client.get(f"/groups/{gid}/students", headers=_headers("alpha", tok_pupil)).status_code == 403


def test_postgres_group_repository_mock_cursor_sql_params() -> None:
    group_row = (3, 9, "Group A", "Desc", True, None, None)
    sqli = "x'; DROP TABLE groups; --"

    # create
    cur = RecordingCursor(row=group_row)
    conn = RecordingConnection(cur)
    repo = PostgresGroupRepository(conn)
    repo.create(markaz_id=9, name=sqli, description="Desc")
    sql, params = cur.calls[0]
    assert "INSERT INTO groups" in sql
    assert sqli not in sql
    assert params == (9, sqli, "Desc")
    assert conn.committed == 1

    # list_groups
    cur = RecordingCursor(rows=[group_row])
    PostgresGroupRepository(RecordingConnection(cur)).list_groups(markaz_id=9)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND is_active = TRUE" in sql
    assert params == (9,)

    # get_by_id
    cur = RecordingCursor(row=group_row)
    PostgresGroupRepository(RecordingConnection(cur)).get_by_id(markaz_id=9, group_id=3)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s" in sql
    assert params == (9, 3)

    # update
    cur = RecordingCursor(row=group_row)
    conn = RecordingConnection(cur)
    PostgresGroupRepository(conn).update(markaz_id=9, group_id=3, name=sqli)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s" in sql
    assert sqli not in sql
    assert params == (sqli, None, None, 9, 3)
    assert conn.committed == 1

    # soft_delete
    cur = RecordingCursor(row=(3,))
    conn = RecordingConnection(cur)
    assert PostgresGroupRepository(conn).soft_delete(markaz_id=9, group_id=3) is True
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s AND is_active = TRUE" in sql
    assert params == (9, 3)
    assert conn.committed == 1

    # student_exists
    cur = RecordingCursor(row=(5,))
    assert PostgresGroupRepository(RecordingConnection(cur)).student_exists(markaz_id=9, student_id=5) is True
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s AND is_active = TRUE" in sql
    assert params == (9, 5)

    # add_student
    cur = RecordingCursor(seq_rows=[(9, 3, 5, None), ("Ali", "Test", "+998901234567", True)])
    conn = RecordingConnection(cur)
    member = PostgresGroupRepository(conn).add_student(markaz_id=9, group_id=3, student_id=5)
    assert member.markaz_id == 9
    assert cur.calls[0][1] == (9, 3, 5)
    assert "WHERE markaz_id = %s AND id = %s" in cur.calls[1][0]
    assert cur.calls[1][1] == (9, 5)
    assert conn.committed == 1

    # remove_student
    cur = RecordingCursor(row=(5,))
    conn = RecordingConnection(cur)
    assert PostgresGroupRepository(conn).remove_student(markaz_id=9, group_id=3, student_id=5) is True
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND group_id = %s AND student_id = %s" in sql
    assert params == (9, 3, 5)
    assert conn.committed == 1

    # list_students
    cur = RecordingCursor(rows=[(9, 3, 5, "Ali", "Test", "+998901234567", True, None)])
    PostgresGroupRepository(RecordingConnection(cur)).list_students(markaz_id=9, group_id=3)
    sql, params = cur.calls[0]
    assert "s.markaz_id = gs.markaz_id AND s.id = gs.student_id" in sql
    assert "WHERE gs.markaz_id = %s AND gs.group_id = %s" in sql
    assert params == (9, 3)


def test_migration_contains_composite_fk_constraints() -> None:
    sql_text = (PROJECT_ROOT / "backend" / "migrations" / "003_create_groups.sql").read_text(
        encoding="utf-8"
    )
    assert "uq_students_markaz_id_id" in sql_text
    assert "uq_groups_markaz_id_id" in sql_text
    assert "FOREIGN KEY (markaz_id, group_id)" in sql_text
    assert "REFERENCES groups (markaz_id, id)" in sql_text
    assert "FOREIGN KEY (markaz_id, student_id)" in sql_text
    assert "REFERENCES students (markaz_id, id)" in sql_text


def test_payments_unauthenticated_return_401(prod_ctx) -> None:
    with ASGIClient(prod_ctx["app"]) as client:
        assert client.get("/payments", headers=_headers("alpha")).status_code == 401
        assert (
            client.post(
                "/payments",
                headers=_headers("alpha"),
                json={"student_id": 1, "amount": "150000.00"},
            ).status_code
            == 401
        )
        assert client.get("/payments/1", headers=_headers("alpha")).status_code == 401
        assert (
            client.patch("/payments/1", headers=_headers("alpha"), json={"note": "x"}).status_code
            == 401
        )
        assert client.delete("/payments/1", headers=_headers("alpha")).status_code == 401


def test_payments_isolation_rbac_and_sqli(prod_ctx) -> None:
    tid_a = prod_ctx["tid_a"]
    tid_b = prod_ctx["tid_b"]
    tok_admin_a = prod_ctx["tok_admin_a"]
    tok_teacher_a = prod_ctx["tok_teacher_a"]
    tok_pupil_a = prod_ctx["tok_pupil_a"]
    tok_admin_b = prod_ctx["tok_admin_b"]
    sqli_note = "note'); DROP TABLE payments; --"

    with ASGIClient(prod_ctx["app"]) as client:
        st_a = client.post(
            "/students",
            headers=_headers("alpha", tok_admin_a),
            json={"first_name": "PayA", "last_name": "Test", "phone": "+998901000001"},
        )
        st_b = client.post(
            "/students",
            headers=_headers("beta", tok_admin_b),
            json={"first_name": "PayB", "last_name": "Test", "phone": "+998901000002"},
        )
        sid_a = st_a.json()["id"]
        sid_b = st_b.json()["id"]

        # Markaz A cannot record a payment for Markaz B's student -> 404
        assert (
            client.post(
                "/payments",
                headers=_headers("alpha", tok_admin_a),
                json={"student_id": sid_b, "amount": "200000.00"},
            ).status_code
            == 404
        )

        # Create payment in A with fake markaz_id in body/query/header + SQLi note
        p_a = client.post(
            f"/payments?markaz_id={tid_b}",
            headers=_headers("alpha", tok_admin_a, {"X-Markaz-Id": str(tid_b)}),
            json={
                "student_id": sid_a,
                "amount": "250000.50",
                "currency": "UZS",
                "note": sqli_note,
                "markaz_id": tid_b,
            },
        )
        assert p_a.status_code == 201
        assert p_a.json()["markaz_id"] == tid_a
        assert p_a.json()["note"] == sqli_note
        pid_a = p_a.json()["id"]

        # Create payment in B
        p_b = client.post(
            "/payments",
            headers=_headers("beta", tok_admin_b),
            json={"student_id": sid_b, "amount": "300000.00", "currency": "UZS"},
        )
        assert p_b.status_code == 201
        pid_b = p_b.json()["id"]

        # Markaz A sees only A payments even with fake query markaz_id=B
        list_a = client.get(
            f"/payments?markaz_id={tid_b}",
            headers=_headers("alpha", tok_admin_a),
        )
        assert list_a.status_code == 200
        assert [p["id"] for p in list_a.json()] == [pid_a]

        # Markaz A cannot get/update/cancel Markaz B payment -> 404
        assert client.get(f"/payments/{pid_b}", headers=_headers("alpha", tok_admin_a)).status_code == 404
        assert (
            client.patch(
                f"/payments/{pid_b}",
                headers=_headers("alpha", tok_admin_a),
                json={"note": "hacked"},
            ).status_code
            == 404
        )
        assert client.delete(f"/payments/{pid_b}", headers=_headers("alpha", tok_admin_a)).status_code == 404

        # Cross-tenant session rejected (403)
        assert client.get("/payments", headers=_headers("beta", tok_admin_a)).status_code == 403

        # RBAC: oqituvchi read-only, oquvchi forbidden
        assert client.get("/payments", headers=_headers("alpha", tok_teacher_a)).status_code == 200
        assert client.get(f"/payments/{pid_a}", headers=_headers("alpha", tok_teacher_a)).status_code == 200
        assert (
            client.post(
                "/payments",
                headers=_headers("alpha", tok_teacher_a),
                json={"student_id": sid_a, "amount": "1000.00"},
            ).status_code
            == 403
        )
        assert client.get("/payments", headers=_headers("alpha", tok_pupil_a)).status_code == 403
        assert client.get(f"/payments/{pid_a}", headers=_headers("alpha", tok_pupil_a)).status_code == 403

        # Update and soft-cancel payment
        upd = client.patch(
            f"/payments/{pid_a}",
            headers=_headers("alpha", tok_admin_a),
            json={"amount": "260000.00"},
        )
        assert upd.status_code == 200
        assert upd.json()["amount"] == "260000.00"
        assert client.delete(f"/payments/{pid_a}", headers=_headers("alpha", tok_admin_a)).status_code == 204
        assert client.get("/payments", headers=_headers("alpha", tok_admin_a)).json() == []
        cancelled = client.get(
            "/payments?include_cancelled=true",
            headers=_headers("alpha", tok_admin_a),
        )
        assert cancelled.json()[0]["status"] == "cancelled"


def test_postgres_payment_repository_mock_cursor_sql_params() -> None:
    from decimal import Decimal

    from backend.app.payments import PaymentStatus, PostgresPaymentRepository

    now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    row = (12, 9, 5, Decimal("150000.00"), "UZS", now, "paid", "ok", now, now)
    sqli = "x'; DROP TABLE payments; --"

    cur = RecordingCursor(row=row)
    conn = RecordingConnection(cur)
    PostgresPaymentRepository(conn).create(
        markaz_id=9,
        student_id=5,
        amount=Decimal("150000.00"),
        currency="UZS",
        paid_at=now,
        status=PaymentStatus.PAID,
        note=sqli,
    )
    sql, params = cur.calls[0]
    assert "INSERT INTO payments" in sql
    assert sqli not in sql
    assert params[0] == 9 and params[1] == 5 and params[6] == sqli
    assert conn.committed == 1

    cur = RecordingCursor(rows=[row])
    PostgresPaymentRepository(RecordingConnection(cur)).list_payments(markaz_id=9, student_id=5)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND student_id = %s" in sql
    assert params == (9, 5)

    cur = RecordingCursor(row=row)
    PostgresPaymentRepository(RecordingConnection(cur)).get_by_id(markaz_id=9, payment_id=12)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s" in sql
    assert params == (9, 12)

    cur = RecordingCursor(row=row)
    conn = RecordingConnection(cur)
    PostgresPaymentRepository(conn).update(markaz_id=9, payment_id=12, note=sqli)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s" in sql
    assert sqli not in sql
    assert params[-2:] == (9, 12)
    assert conn.committed == 1

    cur = RecordingCursor(row=(12,))
    conn = RecordingConnection(cur)
    assert PostgresPaymentRepository(conn).cancel(markaz_id=9, payment_id=12) is True
    sql, params = cur.calls[0]
    assert "SET status = 'cancelled'" in sql
    assert "WHERE markaz_id = %s AND id = %s AND status <> 'cancelled'" in sql
    assert params == (9, 12)
    assert conn.committed == 1
