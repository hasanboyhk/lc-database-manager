"""Ko'p markazli (multi-tenant) izolyatsiya va autentifikatsiya testlari.

Faqat sun'iy (fake) ma'lumotlar ishlatiladi.
"""

from __future__ import annotations

import ast
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

# Add project root to sys.path so `backend.app.*` imports work without packaging.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.auth import (  # noqa: E402
    AccountLockedError,
    AuthService,
    CrossTenantAccessError,
    InvalidCredentialsError,
    Role,
    SessionError,
    User,
    UserAlreadyExistsError,
    hash_password,
    verify_password,
)
from backend.app.auth.session import get_secret_key  # noqa: E402
from backend.app.tenants import (  # noqa: E402
    InvalidHostError,
    Tenant,
    TenantNotFoundError,
    TenantService,
    extract_subdomain_from_host,
    get_base_domain,
)

TEST_BASE_DOMAIN = "example.test"
TEST_SECRET_KEY = "synthetic-test-secret-key-at-least-32-bytes-long"


class FakeTenantRepository:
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
        tenant = self._by_slug.get(slug)
        return tenant if tenant and tenant.is_active else None

    def get_by_id(self, tenant_id: int) -> Tenant | None:
        tenant = self._by_id.get(tenant_id)
        return tenant if tenant and tenant.is_active else None


class FakeUserRepository:
    """In-memory fake enforcing WHERE markaz_id = <joriy markaz> on every call."""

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
        for existing in self._users.values():
            if existing.markaz_id == markaz_id and existing.username == username:
                raise UserAlreadyExistsError(
                    f"'{username}' foydalanuvchisi bu markazda allaqachon mavjud."
                )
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
        for user in self._users.values():
            if user.markaz_id == markaz_id and user.username == username:
                return user
        return None

    def get_user_by_id(self, *, markaz_id: int, user_id: int) -> User | None:
        user = self._users.get(user_id)
        if user is None or user.markaz_id != markaz_id:
            return None
        return user

    def list_users(self, *, markaz_id: int) -> list[User]:
        return [u for u in self._users.values() if u.markaz_id == markaz_id]

    def record_failed_login(
        self,
        *,
        markaz_id: int,
        user_id: int,
        max_attempts: int,
        locked_until: datetime | None,
    ) -> User | None:
        user = self.get_user_by_id(markaz_id=markaz_id, user_id=user_id)
        if user is None:
            return None
        attempts = user.failed_login_attempts + 1
        new_lock = locked_until if attempts >= max_attempts else user.locked_until
        updated = User(
            id=user.id,
            markaz_id=user.markaz_id,
            username=user.username,
            password_hash=user.password_hash,
            role=user.role,
            email=user.email,
            failed_login_attempts=attempts,
            locked_until=new_lock,
            is_active=user.is_active,
        )
        self._users[user.id] = updated
        return updated

    def reset_failed_logins(self, *, markaz_id: int, user_id: int) -> None:
        user = self.get_user_by_id(markaz_id=markaz_id, user_id=user_id)
        if user is None:
            return
        self._users[user.id] = User(
            id=user.id,
            markaz_id=user.markaz_id,
            username=user.username,
            password_hash=user.password_hash,
            role=user.role,
            email=user.email,
            failed_login_attempts=0,
            locked_until=None,
            is_active=user.is_active,
        )


@pytest.fixture
def env_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BASE_DOMAIN", TEST_BASE_DOMAIN)
    monkeypatch.setenv("SECRET_KEY", TEST_SECRET_KEY)


@pytest.fixture
def services(env_config: None) -> tuple[TenantService, AuthService, Tenant, Tenant]:
    tenant_service = TenantService(FakeTenantRepository())
    auth_service = AuthService(
        FakeUserRepository(),
        bcrypt_rounds=4,  # Tez test bajarilishi uchun (ishlab chiqarishda env orqali 12+)
        max_login_attempts=5,
        lock_seconds=900,
    )
    tenant_a = tenant_service.create_tenant("markaz-a", "Markaz A (Test)")
    tenant_b = tenant_service.create_tenant("markaz-b", "Markaz B (Test)")
    return tenant_service, auth_service, tenant_a, tenant_b


def test_base_domain_comes_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BASE_DOMAIN", raising=False)
    with pytest.raises(InvalidHostError):
        get_base_domain()

    monkeypatch.setenv("BASE_DOMAIN", "custom-platform.test")
    assert get_base_domain() == "custom-platform.test"
    assert extract_subdomain_from_host("alpha.custom-platform.test") == "alpha"
    assert extract_subdomain_from_host("custom-platform.test") is None


def test_host_header_validation(env_config: None) -> None:
    assert extract_subdomain_from_host(f"markaz-a.{TEST_BASE_DOMAIN}") == "markaz-a"
    assert extract_subdomain_from_host(f"markaz-a.{TEST_BASE_DOMAIN}:8000") == "markaz-a"
    assert extract_subdomain_from_host(TEST_BASE_DOMAIN) is None

    for bad_host in [
        "",
        "evil.other-domain.test",
        f"nested.sub.{TEST_BASE_DOMAIN}",
        f"www.{TEST_BASE_DOMAIN}",
        "127.0.0.1:8000",
        "[::1]:8000",
        f"markaz-a.{TEST_BASE_DOMAIN},evil.test",
    ]:
        with pytest.raises(InvalidHostError):
            extract_subdomain_from_host(bad_host)


def test_markaz_a_cannot_see_markaz_b_users(services) -> None:
    tenant_service, auth_service, tenant_a, tenant_b = services

    user_a = auth_service.register(
        markaz_id=tenant_a.id,
        username="admin_a",
        password="TestPasswordA!123",
        role=Role.MARKAZ_ADMIN,
    )
    user_b = auth_service.register(
        markaz_id=tenant_b.id,
        username="admin_b",
        password="TestPasswordB!123",
        role=Role.MARKAZ_ADMIN,
    )

    resolved_a = tenant_service.require_tenant_from_host(f"markaz-a.{TEST_BASE_DOMAIN}")
    _, token_a = auth_service.login(
        markaz_id=resolved_a.id,
        username="admin_a",
        password="TestPasswordA!123",
    )
    session_a = auth_service.authenticate_session(
        token=token_a,
        current_markaz_id=resolved_a.id,
    )

    users_visible_to_a = auth_service.list_users_for_tenant(
        session=session_a,
        current_markaz_id=resolved_a.id,
    )
    assert [u.id for u in users_visible_to_a] == [user_a.id]
    assert all(u.markaz_id == tenant_a.id for u in users_visible_to_a)

    # Markaz A foydalanuvchisi markaz B foydalanuvchisini ID orqali ololmaydi.
    fetched = auth_service.get_user_for_tenant(
        session=session_a,
        current_markaz_id=resolved_a.id,
        target_user_id=user_b.id,
    )
    assert fetched is None


def test_session_from_markaz_a_rejected_on_markaz_b_host(services) -> None:
    tenant_service, auth_service, tenant_a, tenant_b = services

    auth_service.register(
        markaz_id=tenant_a.id,
        username="teacher_a",
        password="TeacherPassA!123",
        role=Role.OQITUVCHI,
    )
    _, token_a = auth_service.login(
        markaz_id=tenant_a.id,
        username="teacher_a",
        password="TeacherPassA!123",
    )

    resolved_b = tenant_service.require_tenant_from_host(f"markaz-b.{TEST_BASE_DOMAIN}")
    with pytest.raises(CrossTenantAccessError):
        auth_service.authenticate_session(
            token=token_a,
            current_markaz_id=resolved_b.id,
        )


def test_client_supplied_markaz_id_does_not_bypass_host_resolution(services) -> None:
    tenant_service, auth_service, tenant_a, tenant_b = services

    auth_service.register(
        markaz_id=tenant_a.id,
        username="user_a",
        password="UserPassA!123",
    )
    auth_service.register(
        markaz_id=tenant_b.id,
        username="user_b",
        password="UserPassB!123",
    )

    # Mijoz soxta markaz_id yuborgan taqdirda ham faqat Host sarlavhasiga tayaniladi.
    request_host = f"markaz-a.{TEST_BASE_DOMAIN}"
    _client_fake_markaz_id = tenant_b.id
    resolved_tenant = tenant_service.require_tenant_from_host(request_host)
    assert resolved_tenant.id == tenant_a.id
    assert resolved_tenant.id != _client_fake_markaz_id

    _, token_a = auth_service.login(
        markaz_id=resolved_tenant.id,
        username="user_a",
        password="UserPassA!123",
    )
    session_a = auth_service.authenticate_session(
        token=token_a,
        current_markaz_id=resolved_tenant.id,
    )

    with pytest.raises(CrossTenantAccessError):
        auth_service.list_users_for_tenant(
            session=session_a,
            current_markaz_id=_client_fake_markaz_id,
        )


def test_same_username_allowed_in_different_tenants_but_isolated(services) -> None:
    _, auth_service, tenant_a, tenant_b = services

    user_a = auth_service.register(
        markaz_id=tenant_a.id,
        username="owner",
        password="OwnerPasswordA!1",
    )
    user_b = auth_service.register(
        markaz_id=tenant_b.id,
        username="owner",
        password="OwnerPasswordB!2",
    )
    assert user_a.id != user_b.id
    assert user_a.markaz_id == tenant_a.id
    assert user_b.markaz_id == tenant_b.id

    with pytest.raises(InvalidCredentialsError):
        auth_service.login(
            markaz_id=tenant_b.id,
            username="owner",
            password="OwnerPasswordA!1",
        )


def test_unknown_subdomain_raises_not_found(services) -> None:
    tenant_service, _, _, _ = services
    with pytest.raises(TenantNotFoundError):
        tenant_service.require_tenant_from_host(f"mavjud-emas.{TEST_BASE_DOMAIN}")


def test_password_is_hashed_with_bcrypt_not_plaintext() -> None:
    plain = "VerySecretTestPass!99"
    hashed = hash_password(plain, rounds=4)
    assert hashed != plain
    assert hashed.startswith("$2")
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPassword!00", hashed) is False


def test_login_lockout_after_five_failed_attempts(services) -> None:
    _, auth_service, tenant_a, _ = services
    auth_service.register(
        markaz_id=tenant_a.id,
        username="student_test",
        password="CorrectPassword!1",
        role=Role.OQUVCHI,
    )

    now = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)
    for _ in range(5):
        with pytest.raises(InvalidCredentialsError):
            auth_service.login(
                markaz_id=tenant_a.id,
                username="student_test",
                password="WrongPassword!99",
                now=now,
            )

    with pytest.raises(AccountLockedError):
        auth_service.login(
            markaz_id=tenant_a.id,
            username="student_test",
            password="CorrectPassword!1",
            now=now,
        )


def test_secret_key_missing_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(SessionError):
        get_secret_key()


def test_postgres_user_repository_queries_include_markaz_id() -> None:
    repo_path = PROJECT_ROOT / "backend" / "app" / "auth" / "repository.py"
    source = repo_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    pg_cls = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "PostgresUserRepository"
    )
    methods = {
        node.name: node
        for node in pg_cls.body
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    }

    assert set(methods.keys()) == {
        "create_user",
        "get_user_by_username",
        "get_user_by_id",
        "list_users",
        "record_failed_login",
        "reset_failed_logins",
        "revoke_sessions",
    }

    for name, fn in methods.items():
        segment = ast.get_source_segment(source, fn) or ""
        assert "markaz_id" in segment, f"{name} markaz_id dan foydalanmayapti"
        if name != "create_user":
            assert "WHERE markaz_id = %s" in segment, (
                f"{name} da 'WHERE markaz_id = %s' topilmadi"
            )
        assert "%s" in segment, f"{name} parametrlangan SQL (%s) ishlatmayapti"


class RecordingCursor:
    """Mock PostgreSQL cursor recording every (sql, params) execute call."""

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


def test_postgres_user_repository_mock_cursor_sql_params() -> None:
    from backend.app.auth.repository import PostgresUserRepository

    sample_row = (
        10,
        42,
        "test_user",
        "$2b$04$syntheticfakehashvalue",
        "markaz_admin",
        "test@example.test",
        0,
        None,
        True,
        None,
        None,
    )
    malicious_username = "admin' OR 1=1 --"

    # create_user
    cur = RecordingCursor(row=sample_row)
    conn = RecordingConnection(cur)
    repo = PostgresUserRepository(conn)
    repo.create_user(
        markaz_id=42,
        username=malicious_username,
        password_hash="$2b$04$syntheticfakehashvalue",
        role=Role.MARKAZ_ADMIN,
        email="test@example.test",
    )
    sql, params = cur.calls[0]
    assert "INSERT INTO users" in sql
    assert "%s" in sql
    assert malicious_username not in sql
    assert params[0] == 42
    assert params[1] == malicious_username
    assert conn.committed == 1

    # get_user_by_username
    cur = RecordingCursor(row=sample_row)
    repo = PostgresUserRepository(RecordingConnection(cur))
    repo.get_user_by_username(markaz_id=42, username=malicious_username)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND username = %s" in sql
    assert malicious_username not in sql
    assert params == (42, malicious_username)

    # get_user_by_id
    cur = RecordingCursor(row=sample_row)
    repo = PostgresUserRepository(RecordingConnection(cur))
    repo.get_user_by_id(markaz_id=42, user_id=10)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s" in sql
    assert params == (42, 10)

    # list_users
    cur = RecordingCursor(rows=[sample_row])
    repo = PostgresUserRepository(RecordingConnection(cur))
    repo.list_users(markaz_id=42)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s" in sql
    assert params == (42,)

    # record_failed_login
    lock_ts = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    cur = RecordingCursor(row=sample_row)
    conn = RecordingConnection(cur)
    repo = PostgresUserRepository(conn)
    repo.record_failed_login(
        markaz_id=42,
        user_id=10,
        max_attempts=5,
        locked_until=lock_ts,
    )
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s" in sql
    assert params == (5, lock_ts, 42, 10)
    assert conn.committed == 1

    # reset_failed_logins
    cur = RecordingCursor()
    conn = RecordingConnection(cur)
    repo = PostgresUserRepository(conn)
    repo.reset_failed_logins(markaz_id=42, user_id=10)
    sql, params = cur.calls[0]
    assert "WHERE markaz_id = %s AND id = %s" in sql
    assert params == (42, 10)
    assert conn.committed == 1


def test_postgres_tenant_repository_mock_cursor_sql_params() -> None:
    from backend.app.tenants.repository import PostgresTenantRepository

    row = (7, "alpha-lc", "Alpha LC (Test)", True, None, None)

    cur = RecordingCursor(row=row)
    conn = RecordingConnection(cur)
    repo = PostgresTenantRepository(conn)
    created = repo.create(slug="alpha-lc", name="Alpha LC (Test)")
    sql, params = cur.calls[0]
    assert "INSERT INTO tenants" in sql
    assert params == ("alpha-lc", "Alpha LC (Test)")
    assert created.id == 7
    assert conn.committed == 1

    cur = RecordingCursor(row=row)
    repo = PostgresTenantRepository(RecordingConnection(cur))
    repo.get_by_slug("alpha-lc")
    sql, params = cur.calls[0]
    assert "WHERE slug = %s AND is_active = TRUE" in sql
    assert params == ("alpha-lc",)

    cur = RecordingCursor(row=row)
    repo = PostgresTenantRepository(RecordingConnection(cur))
    repo.get_by_id(7)
    sql, params = cur.calls[0]
    assert "WHERE id = %s AND is_active = TRUE" in sql
    assert params == (7,)


def test_root_domain_onboarding_creates_tenant_and_admin(services) -> None:
    tenant_service, auth_service, _, _ = services

    # Subdomaindan yangi markaz ochish mumkin emas.
    with pytest.raises(InvalidHostError):
        auth_service.register_tenant_and_admin(
            tenant_service=tenant_service,
            host=f"markaz-a.{TEST_BASE_DOMAIN}",
            slug="yangi-lc",
            tenant_name="Yangi LC (Test)",
            username="new_owner",
            password="StrongPassword!123",
        )

    tenant, admin = auth_service.register_tenant_and_admin(
        tenant_service=tenant_service,
        host=TEST_BASE_DOMAIN,
        slug="yangi-lc",
        tenant_name="Yangi LC (Test)",
        username="new_owner",
        password="StrongPassword!123",
        email="owner@example.test",
    )
    assert tenant.slug == "yangi-lc"
    assert admin.markaz_id == tenant.id
    assert admin.role == Role.MARKAZ_ADMIN
    assert admin.password_hash != "StrongPassword!123"
    assert admin.password_hash.startswith("$2")


def test_http_tenant_isolation_and_auth_flows(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    import httpx

    from backend.app.auth.router import get_auth_service
    from backend.app.main import create_app
    from backend.app.tenants.router import get_tenant_service

    monkeypatch.setenv("BASE_DOMAIN", TEST_BASE_DOMAIN)
    monkeypatch.setenv("SECRET_KEY", TEST_SECRET_KEY)
    monkeypatch.setenv("PLATFORM_ADMIN_KEY", "synthetic-platform-admin-key-32bytes")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")

    tenant_service = TenantService(FakeTenantRepository())
    auth_service = AuthService(
        FakeUserRepository(),
        bcrypt_rounds=4,
        max_login_attempts=5,
        lock_seconds=900,
    )

    app = create_app()
    app.dependency_overrides[get_tenant_service] = lambda: tenant_service
    app.dependency_overrides[get_auth_service] = lambda: auth_service

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Root domainda markaz A va markaz B + birinchi admin yaratish
            reg_a = await client.post(
                "/auth/register",
                headers={"Host": TEST_BASE_DOMAIN},
                json={
                    "slug": "alpha",
                    "tenant_name": "Alpha Center",
                    "username": "admin_alpha",
                    "password": "AlphaPassword!123",
                    "markaz_id": 99999,  # Soxta markaz_id e'tiborga olinmasligi kerak
                },
            )
            assert reg_a.status_code == 201
            tenant_a_id = reg_a.json()["tenant"]["id"]
            assert reg_a.json()["user"]["markaz_id"] == tenant_a_id
            assert tenant_a_id != 99999

            reg_b = await client.post(
                "/auth/register",
                headers={"Host": TEST_BASE_DOMAIN},
                json={
                    "slug": "beta",
                    "tenant_name": "Beta Center",
                    "username": "admin_beta",
                    "password": "BetaPassword!123",
                },
            )
            assert reg_b.status_code == 201
            tenant_b_id = reg_b.json()["tenant"]["id"]

            # 2. Subdomainda /auth/register rad etiladi
            reg_sub = await client.post(
                "/auth/register",
                headers={"Host": f"alpha.{TEST_BASE_DOMAIN}"},
                json={
                    "slug": "gamma",
                    "tenant_name": "Gamma Center",
                    "username": "admin_gamma",
                    "password": "GammaPassword!123",
                },
            )
            assert reg_sub.status_code == 400

            # 3. POST /tenants ruxsatsiz va subdomendan rad etiladi
            assert (
                await client.post(
                    "/tenants",
                    headers={"Host": TEST_BASE_DOMAIN},
                    json={"slug": "unauth", "name": "Unauth Center"},
                )
            ).status_code == 403
            assert (
                await client.post(
                    "/tenants",
                    headers={
                        "Host": f"alpha.{TEST_BASE_DOMAIN}",
                        "X-Platform-Admin-Key": "synthetic-platform-admin-key-32bytes",
                    },
                    json={"slug": "sub-create", "name": "Sub Create"},
                )
            ).status_code == 400

            # 4. Markaz A login + body/query orqali yuborilgan soxta markaz_id ishlamaydi
            login_a = await client.post(
                f"/auth/login?markaz_id={tenant_b_id}",
                headers={"Host": f"alpha.{TEST_BASE_DOMAIN}"},
                json={
                    "username": "admin_alpha",
                    "password": "AlphaPassword!123",
                    "markaz_id": tenant_b_id,
                },
            )
            assert login_a.status_code == 200
            assert login_a.json()["markaz_id"] == tenant_a_id
            set_cookie = login_a.headers.get("set-cookie", "").lower()
            assert "httponly" in set_cookie
            assert "secure" in set_cookie
            assert "samesite=lax" in set_cookie
            assert "domain=" not in set_cookie
            session_cookie = login_a.cookies.get("osson_session")
            assert session_cookie

            # 5. Markaz A sessiyasi Markaz B Host da rad etiladi (403)
            cookie_header = f"osson_session={session_cookie}"
            cross_me = await client.get(
                "/auth/me",
                headers={"Host": f"beta.{TEST_BASE_DOMAIN}", "Cookie": cookie_header},
            )
            assert cross_me.status_code == 403

            cross_users = await client.get(
                f"/auth/users?markaz_id={tenant_a_id}",
                headers={"Host": f"beta.{TEST_BASE_DOMAIN}", "Cookie": cookie_header},
            )
            assert cross_users.status_code == 403

            # 6. Markaz A o'z Host da faqat o'z foydalanuvchisini ko'radi
            own_users = await client.get(
                f"/auth/users?markaz_id={tenant_b_id}",
                headers={"Host": f"alpha.{TEST_BASE_DOMAIN}", "Cookie": cookie_header},
            )
            assert own_users.status_code == 200
            assert [u["markaz_id"] for u in own_users.json()] == [tenant_a_id]

    asyncio.run(_run())
