from __future__ import annotations

from typing import Any
from datetime import datetime, timedelta, timezone

from ..attendance.models import Attendance
from ..auth.models import (
    AccountLockedError,
    ForbiddenError,
    InvalidCredentialsError,
    PlatformAdmin,
    Role,
    SessionData,
    UserAlreadyExistsError,
    ValidationError,
)
from ..auth.password import hash_password, verify_password
from ..auth.repository import PlatformAdminRepository
from ..auth.service import (
    DEFAULT_LOCK_SECONDS,
    DEFAULT_MAX_LOGIN_ATTEMPTS,
    validate_username,
)
from ..auth.session import create_session_token
from ..groups.models import Group
from ..payments.models import Payment
from ..students.models import Student
from ..tenants.models import Tenant, TenantNotFoundError
from .models import AuditLog, sanitize_metadata
from .repository import SuperadminRepository


class SuperadminService:
    def __init__(self, repo: SuperadminRepository) -> None:
        self._repo = repo

    def bootstrap_platform_admin(
        self,
        *,
        username: str,
        password: str,
        email: str | None = None,
    ) -> PlatformAdmin:
        """Create the only initial platform admin; the route protects this call."""
        platform_repo = self._repo
        count = platform_repo.count_platform_admins()
        if count != 0:
            raise UserAlreadyExistsError("Platforma superadmini allaqachon sozlangan.")
        normalized = validate_username(username)
        if email and ("@" not in email or len(email.strip()) > 255):
            raise ValidationError("Email manzili noto'g'ri.")
        return platform_repo.create_platform_admin(
            username=normalized,
            password_hash=hash_password(password),
            email=email.strip().lower() if email else None,
        )

    def login_platform_admin(
        self,
        *,
        username: str,
        password: str,
        now: datetime | None = None,
    ) -> tuple[PlatformAdmin, str]:
        platform_repo = self._repo
        normalized = username.strip().lower()
        current_dt = now if now is not None else datetime.now(timezone.utc)
        admin = platform_repo.get_platform_admin(username=normalized)
        if admin is None or not admin.is_active:
            raise InvalidCredentialsError("Username yoki parol noto'g'ri.")
        if admin.locked_until is not None and admin.locked_until > current_dt:
            raise AccountLockedError("Akkaunt vaqtinchalik bloklangan.")
        if not verify_password(password, admin.password_hash):
            platform_repo.record_failed_platform_login(
                admin_id=admin.id,
                max_attempts=DEFAULT_MAX_LOGIN_ATTEMPTS,
                locked_until=current_dt + timedelta(seconds=DEFAULT_LOCK_SECONDS),
            )
            raise InvalidCredentialsError("Username yoki parol noto'g'ri.")
        if admin.failed_login_attempts > 0 or admin.locked_until is not None:
            platform_repo.reset_failed_platform_logins(admin_id=admin.id)
        token = create_session_token(
            user_id=admin.id,
            markaz_id=0,
            role=Role.SUPERADMIN,
            now=int(current_dt.timestamp()),
        )
        return admin, token

    @staticmethod
    def _require_superadmin(session: SessionData) -> None:
        if session.role != Role.SUPERADMIN:
            raise ForbiddenError("Bu amal faqat superadmin uchun ruxsat etilgan.")

    def _log(
        self,
        *,
        session: SessionData,
        markaz_id: int | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditLog:
        return self._repo.insert_audit_log(
            actor_user_id=session.user_id,
            actor_role=session.role.value,
            markaz_id=markaz_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata=sanitize_metadata(metadata),
        )

    def list_tenants(self, *, session: SessionData) -> list[Tenant]:
        self._require_superadmin(session)
        tenants = self._repo.list_tenants()
        self._log(
            session=session,
            markaz_id=None,
            action="superadmin.list_tenants",
            resource_type="tenant",
            metadata={"count": len(tenants)},
        )
        return tenants

    def _ensure_tenant(self, markaz_id: int) -> None:
        if not self._repo.tenant_exists(markaz_id=markaz_id):
            raise TenantNotFoundError("O'quv markazi topilmadi.")

    def get_tenant_students(
        self,
        *,
        session: SessionData,
        markaz_id: int,
    ) -> list[Student]:
        self._require_superadmin(session)
        self._ensure_tenant(markaz_id)
        rows = self._repo.list_tenant_students(markaz_id=markaz_id)
        self._log(
            session=session,
            markaz_id=markaz_id,
            action="superadmin.view_tenant_students",
            resource_type="student",
            resource_id=None,
            metadata={"count": len(rows)},
        )
        return rows

    def get_tenant_groups(
        self,
        *,
        session: SessionData,
        markaz_id: int,
    ) -> list[Group]:
        self._require_superadmin(session)
        self._ensure_tenant(markaz_id)
        rows = self._repo.list_tenant_groups(markaz_id=markaz_id)
        self._log(
            session=session,
            markaz_id=markaz_id,
            action="superadmin.view_tenant_groups",
            resource_type="group",
            resource_id=None,
            metadata={"count": len(rows)},
        )
        return rows

    def get_tenant_payments(
        self,
        *,
        session: SessionData,
        markaz_id: int,
    ) -> list[Payment]:
        self._require_superadmin(session)
        self._ensure_tenant(markaz_id)
        rows = self._repo.list_tenant_payments(markaz_id=markaz_id)
        self._log(
            session=session,
            markaz_id=markaz_id,
            action="superadmin.view_tenant_payments",
            resource_type="payment",
            resource_id=None,
            metadata={"count": len(rows)},
        )
        return rows

    def get_tenant_attendance(
        self,
        *,
        session: SessionData,
        markaz_id: int,
    ) -> list[Attendance]:
        self._require_superadmin(session)
        self._ensure_tenant(markaz_id)
        rows = self._repo.list_tenant_attendance(markaz_id=markaz_id)
        self._log(
            session=session,
            markaz_id=markaz_id,
            action="superadmin.view_tenant_attendance",
            resource_type="attendance",
            resource_id=None,
            metadata={"count": len(rows)},
        )
        return rows

    def list_audit_logs(
        self,
        *,
        session: SessionData,
        markaz_id: int | None = None,
        limit: int = 100,
    ) -> list[AuditLog]:
        self._require_superadmin(session)
        return self._repo.list_audit_logs(markaz_id=markaz_id, limit=limit)
