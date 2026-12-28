from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from .attendance.repository import PostgresAttendanceRepository
from .attendance.router import get_attendance_service
from .attendance.router import router as attendance_router
from .attendance.service import AttendanceService
from .auth.repository import PostgresUserRepository
from .auth.router import get_auth_service, get_platform_admin_service
from .auth.router import router as auth_router
from .auth.service import AuthService
from .groups.repository import PostgresGroupRepository
from .groups.router import get_group_service
from .groups.router import router as groups_router
from .groups.service import GroupService
from .payments.repository import PostgresPaymentRepository
from .payments.router import get_payment_service
from .payments.router import router as payments_router
from .payments.service import PaymentService
from .students.repository import PostgresStudentRepository
from .students.router import get_student_service
from .students.router import router as students_router
from .students.service import StudentService
from .superadmin.repository import PostgresSuperadminRepository
from .superadmin.router import get_superadmin_service
from .superadmin.router import router as superadmin_router
from .superadmin.service import SuperadminService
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


def provide_student_service(
    conn: Any = Depends(get_db_connection),
) -> StudentService:
    return StudentService(PostgresStudentRepository(conn))


def provide_group_service(
    conn: Any = Depends(get_db_connection),
) -> GroupService:
    return GroupService(PostgresGroupRepository(conn))


def provide_payment_service(
    conn: Any = Depends(get_db_connection),
) -> PaymentService:
    return PaymentService(PostgresPaymentRepository(conn))


def provide_attendance_service(
    conn: Any = Depends(get_db_connection),
) -> AttendanceService:
    return AttendanceService(PostgresAttendanceRepository(conn))


def provide_superadmin_service(
    conn: Any = Depends(get_db_connection),
) -> SuperadminService:
    return SuperadminService(PostgresSuperadminRepository(conn))


def create_app() -> FastAPI:
    production = os.environ.get("APP_ENV", "development").strip().lower() == "production"
    app = FastAPI(
        title="Multi-Tenant Learning Center API",
        docs_url=None if production else "/docs",
        redoc_url=None,
        openapi_url=None if production else "/openapi.json",
    )

    class SecurityHeadersMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            response = await call_next(request)
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault("Referrer-Policy", "same-origin")
            if production:
                response.headers.setdefault(
                    "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
                )
            return response

    app.add_middleware(SecurityHeadersMiddleware)

    app.dependency_overrides[get_tenant_service] = provide_tenant_service
    app.dependency_overrides[get_auth_service] = provide_auth_service
    app.dependency_overrides[get_student_service] = provide_student_service
    app.dependency_overrides[get_group_service] = provide_group_service
    app.dependency_overrides[get_payment_service] = provide_payment_service
    app.dependency_overrides[get_attendance_service] = provide_attendance_service
    app.dependency_overrides[get_superadmin_service] = provide_superadmin_service
    app.dependency_overrides[get_platform_admin_service] = provide_superadmin_service

    app.include_router(tenants_router)
    app.include_router(auth_router)
    app.include_router(students_router)
    app.include_router(groups_router)
    app.include_router(payments_router)
    app.include_router(attendance_router)
    app.include_router(superadmin_router)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["health"])
    def readiness() -> dict[str, str]:
        """Readiness probe: verifies that PostgreSQL accepts a short query."""
        try:
            import psycopg

            with psycopg.connect(get_database_url(), connect_timeout=3) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                    cur.fetchone()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database tayyor emas.",
            ) from exc
        return {"status": "ready"}

    return app


app = create_app()
