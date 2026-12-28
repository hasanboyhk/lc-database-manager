from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from ..auth.models import CrossTenantAccessError, ForbiddenError, SessionData
from ..auth.router import get_current_session
from ..tenants.models import Tenant
from ..tenants.router import get_current_tenant
from .models import (
    Attendance,
    AttendanceConflictError,
    AttendanceNotFoundError,
    AttendanceStatus,
    AttendanceValidationError,
)
from .service import AttendanceService

router = APIRouter(prefix="/attendance", tags=["attendance"])


class CreateAttendanceRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    group_id: int = Field(gt=0)
    student_id: int = Field(gt=0)
    attendance_date: date
    status: AttendanceStatus
    note: str | None = Field(default=None, max_length=500)


class UpdateAttendanceRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: AttendanceStatus | None = None
    note: str | None = Field(default=None, max_length=500)


class AttendanceResponse(BaseModel):
    id: int
    markaz_id: int
    group_id: int
    student_id: int
    attendance_date: date
    status: AttendanceStatus
    note: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


def _to_response(record: Attendance) -> AttendanceResponse:
    return AttendanceResponse(
        id=record.id,
        markaz_id=record.markaz_id,
        group_id=record.group_id,
        student_id=record.student_id,
        attendance_date=record.attendance_date,
        status=record.status,
        note=record.note,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def get_attendance_service() -> AttendanceService:
    """Dependency placeholder wired by backend/app/main.py."""
    raise RuntimeError("AttendanceService dependency sozlanmagan.")


@router.post("", response_model=AttendanceResponse, status_code=status.HTTP_201_CREATED)
def create_attendance(
    payload: CreateAttendanceRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: AttendanceService = Depends(get_attendance_service),
) -> AttendanceResponse:
    try:
        record = service.create_attendance(
            session=session,
            current_markaz_id=tenant.id,
            group_id=payload.group_id,
            student_id=payload.student_id,
            attendance_date=payload.attendance_date,
            status=payload.status,
            note=payload.note,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except AttendanceValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except AttendanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except AttendanceConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return _to_response(record)


@router.get("", response_model=list[AttendanceResponse])
def list_attendance(
    group_id: int | None = None,
    student_id: int | None = None,
    attendance_date: date | None = None,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: AttendanceService = Depends(get_attendance_service),
) -> list[AttendanceResponse]:
    try:
        records = service.list_attendance(
            session=session,
            current_markaz_id=tenant.id,
            group_id=group_id,
            student_id=student_id,
            attendance_date=attendance_date,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    return [_to_response(r) for r in records]


@router.get("/{attendance_id}", response_model=AttendanceResponse)
def get_attendance(
    attendance_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: AttendanceService = Depends(get_attendance_service),
) -> AttendanceResponse:
    try:
        record = service.get_attendance(
            session=session,
            current_markaz_id=tenant.id,
            attendance_id=attendance_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except AttendanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_response(record)


@router.patch("/{attendance_id}", response_model=AttendanceResponse)
def update_attendance(
    attendance_id: int,
    payload: UpdateAttendanceRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: AttendanceService = Depends(get_attendance_service),
) -> AttendanceResponse:
    try:
        record = service.update_attendance(
            session=session,
            current_markaz_id=tenant.id,
            attendance_id=attendance_id,
            status=payload.status,
            note=payload.note,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except AttendanceValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except AttendanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_response(record)


@router.delete("/{attendance_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attendance(
    attendance_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: AttendanceService = Depends(get_attendance_service),
) -> None:
    try:
        service.delete_attendance(
            session=session,
            current_markaz_id=tenant.id,
            attendance_id=attendance_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except AttendanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
