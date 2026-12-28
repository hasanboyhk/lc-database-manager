"""Davomat (attendance) moduli uchun ko'p markazli izolyatsiya va ruxsat testlari.

Faqat sun'iy (fake) ma'lumotlar ishlatiladi.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.attendance import AttendanceStatus, PostgresAttendanceRepository  # noqa: E402
from backend.app.auth import Role  # noqa: E402
from backend.app.auth.password import hash_password  # noqa: E402
from backend.app.main import create_app, get_db_connection  # noqa: E402

TEST_BASE_DOMAIN = "example.test"
TEST_SECRET_KEY = "synthetic-attendance-test-secret-32bytes"


class ASGIClient:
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


class UniqueViolation(Exception):
    pass


class FakeAttendanceDBCursor:
    def __init__(self, db: "FakeAttendanceDB") -> None:
        self._db = db
        self._row = None
        self._rows: list[tuple] = []

    def __enter__(self) -> "FakeAttendanceDBCursor":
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
            tid = self._db.next_id["tenant"]
            self._db.next_id["tenant"] += 1
            row = (tid, slug, name, True, now, now)
            self._db.tenants[tid] = row
            self._row = row
        elif "FROM tenants WHERE slug = %s AND is_active = TRUE" in n:
            self._row = next((r for r in self._db.tenants.values() if r[1] == params[0] and r[3]), None)
        elif "FROM tenants WHERE id = %s AND is_active = TRUE" in n:
            r = self._db.tenants.get(params[0])
            self._row = r if r and r[3] else None
        elif n.startswith("INSERT INTO users"):
            markaz_id, username, email, pw_hash, role = params
            now = datetime.now(timezone.utc)
            uid = self._db.next_id["user"]
            self._db.next_id["user"] += 1
            row = (uid, markaz_id, username, pw_hash, role, email, 0, None, True, now, now)
            self._db.users[uid] = row
            self._row = row
        elif "FROM users WHERE markaz_id = %s AND username = %s" in n:
            self._row = next((r for r in self._db.users.values() if r[1] == params[0] and r[2] == params[1]), None)
        elif "FROM users WHERE markaz_id = %s AND id = %s" in n:
            r = self._db.users.get(params[1])
            self._row = r if r and r[1] == params[0] else None
        elif n.startswith("INSERT INTO students"):
            markaz_id, first_name, last_name, phone = params
            now = datetime.now(timezone.utc)
            sid = self._db.next_id["student"]
            self._db.next_id["student"] += 1
            row = (sid, markaz_id, first_name, last_name, phone, True, now, now)
            self._db.students[sid] = row
            self._row = row
        elif "SELECT id FROM students WHERE markaz_id = %s AND id = %s AND is_active = TRUE" in n:
            r = self._db.students.get(params[1])
            self._row = (params[1],) if r and r[1] == params[0] and r[5] else None
        elif "SELECT first_name, last_name, phone, is_active FROM students WHERE markaz_id = %s AND id = %s" in n:
            r = self._db.students.get(params[1])
            self._row = (r[2], r[3], r[4], r[5]) if r and r[1] == params[0] else None
        elif n.startswith("INSERT INTO groups"):
            markaz_id, name, description = params
            now = datetime.now(timezone.utc)
            gid = self._db.next_id["group"]
            self._db.next_id["group"] += 1
            row = (gid, markaz_id, name, description, True, now, now)
            self._db.groups[gid] = row
            self._row = row
        elif "FROM groups WHERE markaz_id = %s AND id = %s" in n:
            r = self._db.groups.get(params[1])
            self._row = r if r and r[1] == params[0] else None
        elif n.startswith("INSERT INTO group_students"):
            markaz_id, gid, sid = params
            now = datetime.now(timezone.utc)
            self._db.group_students[(markaz_id, gid, sid)] = now
            self._row = (markaz_id, gid, sid, now)
        elif "SELECT gs.student_id FROM group_students gs" in n:
            markaz_id, gid, sid = params
            g = self._db.groups.get(gid)
            s = self._db.students.get(sid)
            if (markaz_id, gid, sid) in self._db.group_students and g and g[1] == markaz_id and g[4] and s and s[1] == markaz_id and s[5]:
                self._row = (sid,)
        elif n.startswith("INSERT INTO attendance"):
            markaz_id, gid, sid, att_date, status_val, note = params
            uniq = (markaz_id, gid, sid, att_date)
            if uniq in self._db.attendance_unique:
                raise UniqueViolation("duplicate attendance")
            now = datetime.now(timezone.utc)
            aid = self._db.next_id["attendance"]
            self._db.next_id["attendance"] += 1
            row = (aid, markaz_id, gid, sid, att_date, status_val, note, now, now)
            self._db.attendance[aid] = row
            self._db.attendance_unique.add(uniq)
            self._row = row
        elif "FROM attendance WHERE markaz_id = %s" in n:
            markaz_id = params[0]
            rows = [r for r in self._db.attendance.values() if r[1] == markaz_id]
            idx = 1
            if "AND id = %s" in n:
                aid = params[idx]
                self._row = next((r for r in rows if r[0] == aid), None)
            else:
                if "AND group_id = %s" in n:
                    gid = params[idx]
                    idx += 1
                    rows = [r for r in rows if r[2] == gid]
                if "AND student_id = %s" in n:
                    sid = params[idx]
                    idx += 1
                    rows = [r for r in rows if r[3] == sid]
                if "AND attendance_date = %s" in n:
                    dt = params[idx]
                    rows = [r for r in rows if r[4] == dt]
                self._rows = rows
        elif n.startswith("UPDATE attendance SET status = COALESCE"):
            status_val, note, markaz_id, aid = params
            r = self._db.attendance.get(aid)
            if r and r[1] == markaz_id:
                updated = (
                    r[0], r[1], r[2], r[3], r[4],
                    status_val if status_val is not None else r[5],
                    note if note is not None else r[6],
                    r[7], datetime.now(timezone.utc),
                )
                self._db.attendance[aid] = updated
                self._row = updated
        elif n.startswith("DELETE FROM attendance WHERE markaz_id = %s AND id = %s"):
            markaz_id, aid = params
            r = self._db.attendance.get(aid)
            if r and r[1] == markaz_id:
                self._db.attendance_unique.discard((r[1], r[2], r[3], r[4]))
                del self._db.attendance[aid]
                self._row = (aid,)
        else:
            raise AssertionError(f"Unexpected SQL: {n}")

    def fetchone(self):
        return self._row

    def fetchall(self):
        return list(self._rows)


class FakeAttendanceDB:
    def __init__(self) -> None:
        self.tenants: dict[int, tuple] = {}
        self.users: dict[int, tuple] = {}
        self.students: dict[int, tuple] = {}
        self.groups: dict[int, tuple] = {}
        self.group_students: dict[tuple[int, int, int], datetime] = {}
        self.attendance: dict[int, tuple] = {}
        self.attendance_unique: set[tuple[int, int, int, date]] = set()
        self.next_id = {"tenant": 1, "user": 1, "student": 1, "group": 1, "attendance": 1}

    def cursor(self) -> FakeAttendanceDBCursor:
        return FakeAttendanceDBCursor(self)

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
def ctx(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BASE_DOMAIN", TEST_BASE_DOMAIN)
    monkeypatch.setenv("SECRET_KEY", TEST_SECRET_KEY)
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    monkeypatch.setenv("BCRYPT_ROUNDS", "4")

    db = FakeAttendanceDB()
    app = create_app()
    app.dependency_overrides[get_db_connection] = lambda: (yield db)

    with ASGIClient(app) as client:
        ra = client.post(
            "/auth/register",
            headers={"Host": TEST_BASE_DOMAIN},
            json={"slug": "alpha", "tenant_name": "Alpha", "username": "admin_a", "password": "AdminPasswordA!1"},
        )
        rb = client.post(
            "/auth/register",
            headers={"Host": TEST_BASE_DOMAIN},
            json={"slug": "beta", "tenant_name": "Beta", "username": "admin_b", "password": "AdminPasswordB!1"},
        )
        tid_a = ra.json()["tenant"]["id"]
        tid_b = rb.json()["tenant"]["id"]

        now = datetime.now(timezone.utc)
        for uname, role in [("teacher_a", Role.OQITUVCHI.value), ("pupil_a", Role.OQUVCHI.value)]:
            uid = db.next_id["user"]
            db.next_id["user"] += 1
            db.users[uid] = (uid, tid_a, uname, hash_password("RolePass!123", rounds=4), role, None, 0, None, True, now, now)

        def _login(slug: str, uname: str, pw: str) -> str:
            r = client.post("/auth/login", headers=_headers(slug), json={"username": uname, "password": pw})
            assert r.status_code == 200
            return r.cookies["osson_session"]

        tok_a = _login("alpha", "admin_a", "AdminPasswordA!1")
        tok_teacher_a = _login("alpha", "teacher_a", "RolePass!123")
        tok_pupil_a = _login("alpha", "pupil_a", "RolePass!123")
        tok_b = _login("beta", "admin_b", "AdminPasswordB!1")

        # Seed students, groups, and memberships in A and B
        st_a = client.post("/students", headers=_headers("alpha", tok_a), json={"first_name": "Ali", "last_name": "A", "phone": "+998901112233"}).json()["id"]
        st_a_un = client.post("/students", headers=_headers("alpha", tok_a), json={"first_name": "Free", "last_name": "A", "phone": "+998901112244"}).json()["id"]
        st_b = client.post("/students", headers=_headers("beta", tok_b), json={"first_name": "Vali", "last_name": "B", "phone": "+998905556677"}).json()["id"]
        gr_a = client.post("/groups", headers=_headers("alpha", tok_a), json={"name": "G-A"}).json()["id"]
        gr_b = client.post("/groups", headers=_headers("beta", tok_b), json={"name": "G-B"}).json()["id"]
        assert client.post(f"/groups/{gr_a}/students/{st_a}", headers=_headers("alpha", tok_a)).status_code == 201
        assert client.post(f"/groups/{gr_b}/students/{st_b}", headers=_headers("beta", tok_b)).status_code == 201

        return {
            "app": app,
            "tid_a": tid_a,
            "tid_b": tid_b,
            "tok_a": tok_a,
            "tok_teacher_a": tok_teacher_a,
            "tok_pupil_a": tok_pupil_a,
            "tok_b": tok_b,
            "st_a": st_a,
            "st_a_un": st_a_un,
            "st_b": st_b,
            "gr_a": gr_a,
            "gr_b": gr_b,
        }


def test_attendance_isolation_roles_duplicate_and_sqli(ctx) -> None:
    tid_a = ctx["tid_a"]
    tid_b = ctx["tid_b"]
    tok_a = ctx["tok_a"]
    tok_teacher_a = ctx["tok_teacher_a"]
    tok_pupil_a = ctx["tok_pupil_a"]
    tok_b = ctx["tok_b"]
    st_a, st_a_un, st_b = ctx["st_a"], ctx["st_a_un"], ctx["st_b"]
    gr_a, gr_b = ctx["gr_a"], ctx["gr_b"]

    with ASGIClient(ctx["app"]) as client:
        # Unauthenticated -> 401
        assert client.get("/attendance", headers=_headers("alpha")).status_code == 401

        # Student NOT enrolled in group -> 404
        assert (
            client.post(
                "/attendance",
                headers=_headers("alpha", tok_a),
                json={"group_id": gr_a, "student_id": st_a_un, "attendance_date": "2026-12-28", "status": "present"},
            ).status_code
            == 404
        )

        # Cross-tenant student/group rejected -> 404
        assert (
            client.post(
                "/attendance",
                headers=_headers("alpha", tok_a),
                json={"group_id": gr_a, "student_id": st_b, "attendance_date": "2026-12-28", "status": "present"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/attendance",
                headers=_headers("alpha", tok_a),
                json={"group_id": gr_b, "student_id": st_a, "attendance_date": "2026-12-28", "status": "present"},
            ).status_code
            == 404
        )

        # oqituvchi can create attendance; fake markaz_id in body/query/header ignored
        sqli_note = "ok'); DROP TABLE attendance; --"
        created_a = client.post(
            f"/attendance?markaz_id={tid_b}",
            headers=_headers("alpha", tok_teacher_a, {"X-Markaz-Id": str(tid_b)}),
            json={
                "group_id": gr_a,
                "student_id": st_a,
                "attendance_date": "2026-12-28",
                "status": "present",
                "note": sqli_note,
                "markaz_id": tid_b,
            },
        )
        assert created_a.status_code == 201
        assert created_a.json()["markaz_id"] == tid_a
        assert created_a.json()["note"] == sqli_note
        aid_a = created_a.json()["id"]

        # Duplicate date for same group/student -> 409
        dup = client.post(
            "/attendance",
            headers=_headers("alpha", tok_a),
            json={"group_id": gr_a, "student_id": st_a, "attendance_date": "2026-12-28", "status": "absent"},
        )
        assert dup.status_code == 409

        # Markaz B creates its own attendance
        created_b = client.post(
            "/attendance",
            headers=_headers("beta", tok_b),
            json={"group_id": gr_b, "student_id": st_b, "attendance_date": "2026-12-28", "status": "late"},
        )
        assert created_b.status_code == 201
        aid_b = created_b.json()["id"]

        # Markaz A sees only A attendance
        list_a = client.get(f"/attendance?markaz_id={tid_b}", headers=_headers("alpha", tok_a))
        assert list_a.status_code == 200
        assert [r["id"] for r in list_a.json()] == [aid_a]

        # Markaz A cannot get/update/delete Markaz B attendance -> 404
        assert client.get(f"/attendance/{aid_b}", headers=_headers("alpha", tok_a)).status_code == 404
        assert client.patch(f"/attendance/{aid_b}", headers=_headers("alpha", tok_a), json={"status": "absent"}).status_code == 404
        assert client.delete(f"/attendance/{aid_b}", headers=_headers("alpha", tok_a)).status_code == 404

        # Cross-tenant session -> 403
        assert client.get("/attendance", headers=_headers("beta", tok_a)).status_code == 403

        # oquvchi forbidden on all attendance endpoints -> 403
        assert client.get("/attendance", headers=_headers("alpha", tok_pupil_a)).status_code == 403
        assert client.get(f"/attendance/{aid_a}", headers=_headers("alpha", tok_pupil_a)).status_code == 403
        assert (
            client.post(
                "/attendance",
                headers=_headers("alpha", tok_pupil_a),
                json={"group_id": gr_a, "student_id": st_a, "attendance_date": "2026-12-29", "status": "present"},
            ).status_code
            == 403
        )

        # Update and delete own attendance
        upd = client.patch(f"/attendance/{aid_a}", headers=_headers("alpha", tok_teacher_a), json={"status": "excused"})
        assert upd.status_code == 200
        assert upd.json()["status"] == "excused"
        assert client.delete(f"/attendance/{aid_a}", headers=_headers("alpha", tok_a)).status_code == 204


def test_postgres_attendance_repository_mock_cursor_sql_params() -> None:
    dt = date(2026, 12, 28)
    row = (1, 9, 3, 5, dt, "present", "ok", None, None)
    sqli = "x'; DROP TABLE attendance; --"

    cur = RecordingCursor(row=row)
    conn = RecordingConnection(cur)
    PostgresAttendanceRepository(conn).create(
        markaz_id=9, group_id=3, student_id=5, attendance_date=dt, status=AttendanceStatus.PRESENT, note=sqli
    )
    sql, params = cur.calls[0]
    assert "INSERT INTO attendance" in sql
    assert sqli not in sql
    assert params == (9, 3, 5, dt, "present", sqli)
    assert conn.committed == 1

    cur = RecordingCursor(rows=[row])
    PostgresAttendanceRepository(RecordingConnection(cur)).list_attendance(markaz_id=9, group_id=3)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND group_id = %s" in sql
    assert params == (9, 3)

    cur = RecordingCursor(row=row)
    PostgresAttendanceRepository(RecordingConnection(cur)).get_by_id(markaz_id=9, attendance_id=1)
    assert "WHERE markaz_id = %s AND id = %s" in cur.calls[0][0]
    assert cur.calls[0][1] == (9, 1)

    cur = RecordingCursor(row=row)
    conn = RecordingConnection(cur)
    PostgresAttendanceRepository(conn).update(markaz_id=9, attendance_id=1, status=AttendanceStatus.LATE, note=sqli)
    assert "WHERE markaz_id = %s AND id = %s" in cur.calls[0][0]
    assert sqli not in cur.calls[0][0]
    assert cur.calls[0][1] == ("late", sqli, 9, 1)

    cur = RecordingCursor(row=(1,))
    conn = RecordingConnection(cur)
    assert PostgresAttendanceRepository(conn).delete(markaz_id=9, attendance_id=1) is True
    assert "WHERE markaz_id = %s AND id = %s" in cur.calls[0][0]
    assert cur.calls[0][1] == (9, 1)


def test_attendance_migration_has_composite_fk_and_unique() -> None:
    sql_text = (PROJECT_ROOT / "backend" / "migrations" / "005_create_attendance.sql").read_text(encoding="utf-8")
    assert "FOREIGN KEY (markaz_id, group_id)" in sql_text
    assert "FOREIGN KEY (markaz_id, student_id)" in sql_text
    assert "FOREIGN KEY (markaz_id, group_id, student_id)" in sql_text
    assert "REFERENCES group_students (markaz_id, group_id, student_id)" in sql_text
    assert "UNIQUE (markaz_id, group_id, student_id, attendance_date)" in sql_text
