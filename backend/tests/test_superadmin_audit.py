"""Superadmin cross-tenant ko'rish va audit_logs testlari.

Faqat sun'iy (fake) ma'lumotlar ishlatiladi.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi import HTTPException
from starlette.requests import Request

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.auth import PlatformAdmin, Role  # noqa: E402
from backend.app.auth.router import SUPERADMIN_COOKIE_NAME  # noqa: E402
from backend.app.auth.session import create_session_token, verify_session_token  # noqa: E402
from backend.app.main import create_app, get_db_connection  # noqa: E402
from backend.app.superadmin import sanitize_metadata  # noqa: E402
from backend.app.superadmin.router import get_superadmin_session  # noqa: E402
from backend.app.superadmin.service import SuperadminService  # noqa: E402

TEST_BASE_DOMAIN = "example.test"
TEST_SECRET_KEY = "synthetic-superadmin-test-secret-32bytes"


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

    def delete(self, url: str, **kwargs) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)

    def patch(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)


class FakeSuperadminCursor:
    def __init__(self, db: "FakeSuperadminDB") -> None:
        self._db = db
        self._row = None
        self._rows: list[tuple] = []

    def __enter__(self) -> "FakeSuperadminCursor":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    def execute(self, sql: str, params: tuple = ()) -> None:
        n = " ".join(sql.split())
        self._row = None
        self._rows = []

        if "SELECT id FROM tenants WHERE id = %s" in n:
            tid = params[0]
            self._row = (tid,) if tid in self._db.tenants else None
        elif "FROM tenants ORDER BY id ASC" in n:
            self._rows = list(self._db.tenants.values())
        elif "FROM students WHERE markaz_id = %s" in n:
            self._rows = [r for r in self._db.students if r[1] == params[0]]
        elif "FROM groups WHERE markaz_id = %s" in n:
            self._rows = [r for r in self._db.groups if r[1] == params[0]]
        elif "FROM payments WHERE markaz_id = %s" in n:
            self._rows = [r for r in self._db.payments if r[1] == params[0]]
        elif "FROM attendance WHERE markaz_id = %s" in n:
            self._rows = [r for r in self._db.attendance if r[1] == params[0]]
        elif n.startswith("INSERT INTO audit_logs"):
            actor_uid, actor_role, markaz_id, action, res_type, res_id, meta_json = params
            now = datetime.now(timezone.utc)
            aid = self._db.next_audit_id
            self._db.next_audit_id += 1
            row = (aid, actor_uid, actor_role, markaz_id, action, res_type, res_id, json.loads(meta_json), now)
            self._db.audit_logs.append(row)
            self._row = row
        elif "FROM audit_logs WHERE markaz_id = %s" in n:
            mid, limit = params
            self._rows = [r for r in reversed(self._db.audit_logs) if r[3] == mid][:limit]
        elif "FROM audit_logs ORDER BY" in n:
            limit = params[0]
            self._rows = list(reversed(self._db.audit_logs))[:limit]
        else:
            raise AssertionError(f"Unexpected SQL: {n}")

    def fetchone(self):
        return self._row

    def fetchall(self):
        return list(self._rows)


class FakeSuperadminDB:
    def __init__(self) -> None:
        now = datetime.now(timezone.utc)
        self.tenants = {
            1: (1, "alpha", "Alpha LC", True, now, now),
            2: (2, "beta", "Beta LC", True, now, now),
        }
        self.students = [
            (10, 1, "Ali", "Alpha", "+998901112233", True, now, now),
            (20, 2, "Vali", "Beta", "+998904445566", True, now, now),
        ]
        self.groups = [
            (100, 1, "G-Alpha", None, True, now, now),
            (200, 2, "G-Beta", None, True, now, now),
        ]
        self.payments = [
            (1000, 1, 10, Decimal("200000.00"), "UZS", now, "paid", None, now, now),
            (2000, 2, 20, Decimal("300000.00"), "UZS", now, "paid", None, now, now),
        ]
        self.attendance = [
            (5000, 1, 100, 10, date(2026, 12, 28), "present", None, now, now),
            (6000, 2, 200, 20, date(2026, 12, 28), "absent", None, now, now),
        ]
        self.audit_logs: list[tuple] = []
        self.next_audit_id = 1

    def cursor(self) -> FakeSuperadminCursor:
        return FakeSuperadminCursor(self)

    def commit(self) -> None:
        return None


class FakePlatformAdminRepo:
    def __init__(self) -> None:
        self.admins: dict[int, PlatformAdmin] = {}
        self.next_id = 1

    def count_platform_admins(self) -> int:
        return len(self.admins)

    def create_platform_admin(self, *, username: str, password_hash: str, email=None):
        admin = PlatformAdmin(
            id=self.next_id,
            username=username,
            password_hash=password_hash,
            email=email,
            is_active=True,
        )
        self.admins[admin.id] = admin
        self.next_id += 1
        return admin

    def get_platform_admin(self, *, username: str):
        return next((a for a in self.admins.values() if a.username == username), None)

    def record_failed_platform_login(self, *, admin_id: int, max_attempts: int, locked_until):
        return self.admins.get(admin_id)

    def reset_failed_platform_logins(self, *, admin_id: int) -> None:
        return None


def test_sanitize_metadata_strips_secrets() -> None:
    raw = {
        "count": 3,
        "password": "plain-password",
        "password_hash": "$2b$12$fake",
        "session_token": "abc.def",
        "nested": {
            "secret_key": "top-secret",
            "api_key": "key-123",
            "safe_field": "visible",
        },
        "cookie": "osson_session=xyz",
    }
    cleaned = sanitize_metadata(raw)
    assert cleaned == {"count": 3, "nested": {"safe_field": "visible"}}


def test_malformed_superadmin_cookie_returns_401() -> None:
    request = Request(
        {
            "type": "http",
            "headers": [
                (b"host", TEST_BASE_DOMAIN.encode()),
                (b"cookie", b"osson_superadmin_session=not-a-valid-token"),
            ],
        }
    )
    with pytest.raises(HTTPException) as exc_info:
        get_superadmin_session(request, _root=None)
    assert exc_info.value.status_code == 401


def test_audit_migration_blocks_mutation() -> None:
    migration = (
        PROJECT_ROOT / "backend" / "migrations" / "006_create_audit_logs.sql"
    ).read_text(encoding="utf-8")
    assert "prevent_audit_log_mutation" in migration
    assert "BEFORE UPDATE OR DELETE ON audit_logs" in migration


def test_platform_admin_bootstrap_and_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRET_KEY", TEST_SECRET_KEY)
    service = SuperadminService(FakePlatformAdminRepo())

    admin = service.bootstrap_platform_admin(
        username="platform_owner",
        password="StrongPlatformPass!123",
        email="owner@example.test",
    )
    assert admin.password_hash != "StrongPlatformPass!123"
    assert admin.password_hash.startswith("$2")

    _, token = service.login_platform_admin(
        username="platform_owner",
        password="StrongPlatformPass!123",
    )
    session = verify_session_token(
        token,
        expected_markaz_id=0,
        secret_key=TEST_SECRET_KEY,
    )
    assert session.role == Role.SUPERADMIN
    assert session.user_id == admin.id


def test_superadmin_access_isolation_and_mandatory_audit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BASE_DOMAIN", TEST_BASE_DOMAIN)
    monkeypatch.setenv("SECRET_KEY", TEST_SECRET_KEY)

    db = FakeSuperadminDB()
    app = create_app()
    app.dependency_overrides[get_db_connection] = lambda: (yield db)

    superadmin_token = create_session_token(
        user_id=999,
        markaz_id=1,
        role=Role.SUPERADMIN,
        secret_key=TEST_SECRET_KEY,
    )
    markaz_admin_token = create_session_token(
        user_id=101,
        markaz_id=1,
        role=Role.MARKAZ_ADMIN,
        secret_key=TEST_SECRET_KEY,
    )

    with ASGIClient(app) as client:
        # 1. Oddiy tenant cookie superadmin endpointga kira olmaydi -> 401
        assert (
            client.get(
                "/superadmin/tenants",
                headers={"Host": TEST_BASE_DOMAIN, "Cookie": f"osson_session={markaz_admin_token}"},
            ).status_code
            == 401
        )

        # 2. markaz_admin roli superadmin cookie nomidan yuborilsa ham -> 403
        assert (
            client.get(
                "/superadmin/tenants",
                headers={
                    "Host": TEST_BASE_DOMAIN,
                    "Cookie": f"{SUPERADMIN_COOKIE_NAME}={markaz_admin_token}",
                },
            ).status_code
            == 403
        )

        # 3. Tenant subdomainida superadmin endpoint rad etiladi -> 400
        assert (
            client.get(
                "/superadmin/tenants",
                headers={
                    "Host": f"alpha.{TEST_BASE_DOMAIN}",
                    "Cookie": f"{SUPERADMIN_COOKIE_NAME}={superadmin_token}",
                },
            ).status_code
            == 400
        )

        sa_headers = {
            "Host": TEST_BASE_DOMAIN,
            "Cookie": f"{SUPERADMIN_COOKIE_NAME}={superadmin_token}",
        }

        # 4. Superadmin tenantlar ro'yxatini ko'ra oladi
        tenants_res = client.get("/superadmin/tenants", headers=sa_headers)
        assert tenants_res.status_code == 200
        assert [t["slug"] for t in tenants_res.json()] == ["alpha", "beta"]

        # 5. Superadmin Markaz B ma'lumotlarini ko'ra oladi
        assert [s["markaz_id"] for s in client.get("/superadmin/tenants/2/students", headers=sa_headers).json()] == [2]
        assert [g["markaz_id"] for g in client.get("/superadmin/tenants/2/groups", headers=sa_headers).json()] == [2]
        assert [p["markaz_id"] for p in client.get("/superadmin/tenants/2/payments", headers=sa_headers).json()] == [2]
        assert [a["markaz_id"] for a in client.get("/superadmin/tenants/2/attendance", headers=sa_headers).json()] == [2]

        # 6. Barcha cross-tenant harakatlar audit_logs ga yozilgan
        logs_res = client.get("/superadmin/audit-logs?markaz_id=2", headers=sa_headers)
        assert logs_res.status_code == 200
        actions = {log["action"] for log in logs_res.json()}
        assert actions == {
            "superadmin.view_tenant_students",
            "superadmin.view_tenant_groups",
            "superadmin.view_tenant_payments",
            "superadmin.view_tenant_attendance",
        }
        for log in logs_res.json():
            assert log["actor_user_id"] == 999
            assert log["actor_role"] == "superadmin"
            assert log["markaz_id"] == 2
            meta_str = json.dumps(log["metadata"]).lower()
            assert "password" not in meta_str
            assert "token" not in meta_str
            assert "secret" not in meta_str

        # 7. Audit loglar oddiy API orqali o'chirilmaydi yoki o'zgartirilmaydi
        assert client.delete("/superadmin/audit-logs", headers=sa_headers).status_code in {404, 405}
        assert client.patch("/superadmin/audit-logs", headers=sa_headers, json={}).status_code in {404, 405}
