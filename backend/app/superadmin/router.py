from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from ..attendance.router import AttendanceResponse
from ..attendance.router import _to_response as to_attendance_response
from ..auth.models import ForbiddenError, Role, SessionData, SessionError
from ..auth.router import SUPERADMIN_COOKIE_NAME
from ..auth.session import verify_session_token
from ..groups.router import GroupResponse
from ..groups.router import _to_group_response
from ..payments.router import PaymentResponse
from ..payments.router import _to_response as to_payment_response
from ..students.router import StudentResponse
from ..students.router import _to_response as to_student_response
from ..tenants.models import TenantNotFoundError
from ..tenants.router import TenantResponse, require_root_platform
from .models import AuditLog
from .service import SuperadminService

router = APIRouter(prefix="/superadmin", tags=["superadmin"])


class AuditLogResponse(BaseModel):
    id: int
    actor_user_id: int | None = None
    actor_role: str
    markaz_id: int | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    metadata: dict[str, Any]
    created_at: datetime | None = None


def _to_audit_response(log: AuditLog) -> AuditLogResponse:
    return AuditLogResponse(
        id=log.id,
        actor_user_id=log.actor_user_id,
        actor_role=log.actor_role,
        markaz_id=log.markaz_id,
        action=log.action,
        resource_type=log.resource_type,
        resource_id=log.resource_id,
        metadata=log.metadata,
        created_at=log.created_at,
    )


def get_superadmin_service() -> SuperadminService:
    """Dependency placeholder wired by backend/app/main.py."""
    raise RuntimeError("SuperadminService dependency sozlanmagan.")


def get_superadmin_session(
    request: Request,
    _root: None = Depends(require_root_platform),
) -> SessionData:
    """Authenticate ONLY via the dedicated root-domain superadmin session cookie.

    Regular tenant session cookies are ignored and cannot escalate privileges.
    """
    token = request.cookies.get(SUPERADMIN_COOKIE_NAME, "")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Superadmin sessiyasi talab qilinadi.",
        )

    # Decode mid claim only to pass through verify_session_token signature/expiry check.
    try:
        payload_b64 = token.split(".", 1)[0]
        padding = "=" * (-len(payload_b64) % 4)
        raw_mid = int(json.loads(base64.urlsafe_b64decode(payload_b64 + padding))["mid"])
        session = verify_session_token(token, expected_markaz_id=raw_mid)
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        binascii.Error,
        json.JSONDecodeError,
        SessionError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Superadmin sessiyasi noto'g'ri yoki muddati tugagan.",
        ) from exc

    if session.role != Role.SUPERADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu amal faqat superadmin uchun ruxsat etilgan.",
        )
    return session


@router.get("/tenants", response_model=list[TenantResponse])
def list_tenants(
    session: SessionData = Depends(get_superadmin_session),
    service: SuperadminService = Depends(get_superadmin_service),
) -> list[TenantResponse]:
    try:
        tenants = service.list_tenants(session=session)
    except ForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return [
        TenantResponse(
            id=t.id,
            slug=t.slug,
            name=t.name,
            is_active=t.is_active,
        )
        for t in tenants
    ]


@router.get("/tenants/{markaz_id}/students", response_model=list[StudentResponse])
def get_tenant_students(
    markaz_id: int,
    session: SessionData = Depends(get_superadmin_session),
    service: SuperadminService = Depends(get_superadmin_service),
) -> list[StudentResponse]:
    try:
        rows = service.get_tenant_students(session=session, markaz_id=markaz_id)
    except ForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except TenantNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return [to_student_response(r) for r in rows]


@router.get("/tenants/{markaz_id}/groups", response_model=list[GroupResponse])
def get_tenant_groups(
    markaz_id: int,
    session: SessionData = Depends(get_superadmin_session),
    service: SuperadminService = Depends(get_superadmin_service),
) -> list[GroupResponse]:
    try:
        rows = service.get_tenant_groups(session=session, markaz_id=markaz_id)
    except ForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except TenantNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return [_to_group_response(r) for r in rows]


@router.get("/tenants/{markaz_id}/payments", response_model=list[PaymentResponse])
def get_tenant_payments(
    markaz_id: int,
    session: SessionData = Depends(get_superadmin_session),
    service: SuperadminService = Depends(get_superadmin_service),
) -> list[PaymentResponse]:
    try:
        rows = service.get_tenant_payments(session=session, markaz_id=markaz_id)
    except ForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except TenantNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return [to_payment_response(r) for r in rows]


@router.get("/tenants/{markaz_id}/attendance", response_model=list[AttendanceResponse])
def get_tenant_attendance(
    markaz_id: int,
    session: SessionData = Depends(get_superadmin_session),
    service: SuperadminService = Depends(get_superadmin_service),
) -> list[AttendanceResponse]:
    try:
        rows = service.get_tenant_attendance(session=session, markaz_id=markaz_id)
    except ForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except TenantNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return [to_attendance_response(r) for r in rows]


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    markaz_id: int | None = None,
    limit: int = 100,
    session: SessionData = Depends(get_superadmin_session),
    service: SuperadminService = Depends(get_superadmin_service),
) -> list[AuditLogResponse]:
    """Read-only endpoint: audit logs cannot be modified or deleted via API."""
    try:
        logs = service.list_audit_logs(
            session=session,
            markaz_id=markaz_id,
            limit=limit,
        )
    except ForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return [_to_audit_response(log) for log in logs]
