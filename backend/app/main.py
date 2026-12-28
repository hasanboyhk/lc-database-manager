from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

from fastapi import Depends, FastAPI

from .auth.repository import PostgresUserRepository
from .auth.router import get_auth_service
from .auth.router import router as auth_router
from .auth.service import AuthService
from .tenants.repository import PostgresTenantRepository
from .tenants.router import get_tenant_service
from .tenants.router import router as tenants_router
from .tenants.service import TenantService


def get_database_url() -> str:
    """Read DATABASE_URL from environment variables. Never hardcoded."""
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        raise RuntimeError("DATABASE_URL muhit o'zgaruvchisi belgilanmagan.")
    return dsn


def get_db_connection() -> Generator[Any, None, None]:
    """Open a PostgreSQL connection from DATABASE_URL and close it after request."""
    import psycopg

    dsn = get_database_url()
    conn = psycopg.connect(dsn)
    try:
        yield conn
    finally:
        conn.close()


def provide_tenant_service(
    conn: Any = Depends(get_db_connection),
) -> TenantService:
    return TenantService(PostgresTenantRepository(conn))


def provide_auth_service(
    conn: Any = Depends(get_db_connection),
) -> AuthService:
    return AuthService(PostgresUserRepository(conn))


def create_app() -> FastAPI:
    app = FastAPI(
        title="Multi-Tenant Learning Center API",
        docs_url="/docs",
        redoc_url=None,
    )

    app.dependency_overrides[get_tenant_service] = provide_tenant_service
    app.dependency_overrides[get_auth_service] = provide_auth_service

    app.include_router(tenants_router)
    app.include_router(auth_router)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
