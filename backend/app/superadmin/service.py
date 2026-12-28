from __future__ import annotations

from typing import Any

from ..attendance.models import Attendance
from ..auth.models import ForbiddenError, Role, SessionData
from ..groups.models import Group
from ..payments.models import Payment
from ..students.models import Student
from ..tenants.models import Tenant, TenantNotFoundError
from .models import AuditLog, sanitize_metadata
from .repository import SuperadminRepository


class SuperadminService:
    def __init__(self, repo: SuperadminRepository) -> None:
        self._repo = repo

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
