from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from ..auth.models import CrossTenantAccessError, ForbiddenError, SessionData
from ..auth.router import get_current_session
from ..tenants.models import Tenant
from ..tenants.router import get_current_tenant
from .models import Student, StudentNotFoundError, StudentValidationError
from .service import StudentService

router = APIRouter(prefix="/students", tags=["students"])


class CreateStudentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=7, max_length=20)


class UpdateStudentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, min_length=7, max_length=20)
    is_active: bool | None = None


class StudentResponse(BaseModel):
    id: int
    markaz_id: int
    first_name: str
    last_name: str
    phone: str
    is_active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


def _to_response(student: Student) -> StudentResponse:
    return StudentResponse(
        id=student.id,
        markaz_id=student.markaz_id,
        first_name=student.first_name,
        last_name=student.last_name,
        phone=student.phone,
        is_active=student.is_active,
        created_at=student.created_at,
        updated_at=student.updated_at,
    )


def get_student_service() -> StudentService:
    """Dependency placeholder wired by the application entrypoint."""
    raise RuntimeError("StudentService dependency sozlanmagan.")


@router.post("", response_model=StudentResponse, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: CreateStudentRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: StudentService = Depends(get_student_service),
) -> StudentResponse:
    """Create a student strictly under the Host/session-resolved tenant."""
    try:
        student = service.create_student(
            session=session,
            current_markaz_id=tenant.id,
            first_name=payload.first_name,
            last_name=payload.last_name,
            phone=payload.phone,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except StudentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return _to_response(student)


@router.get("", response_model=list[StudentResponse])
def list_students(
    include_inactive: bool = False,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: StudentService = Depends(get_student_service),
) -> list[StudentResponse]:
    try:
        students = service.list_students(
            session=session,
            current_markaz_id=tenant.id,
            include_inactive=include_inactive,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    return [_to_response(s) for s in students]


@router.get("/{student_id}", response_model=StudentResponse)
def get_student(
    student_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: StudentService = Depends(get_student_service),
) -> StudentResponse:
    try:
        student = service.get_student(
            session=session,
            current_markaz_id=tenant.id,
            student_id=student_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except StudentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_response(student)


@router.patch("/{student_id}", response_model=StudentResponse)
def update_student(
    student_id: int,
    payload: UpdateStudentRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: StudentService = Depends(get_student_service),
) -> StudentResponse:
    try:
        student = service.update_student(
            session=session,
            current_markaz_id=tenant.id,
            student_id=student_id,
            first_name=payload.first_name,
            last_name=payload.last_name,
            phone=payload.phone,
            is_active=payload.is_active,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except StudentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except StudentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_response(student)


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(
    student_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: StudentService = Depends(get_student_service),
) -> None:
    """Soft-delete a student (sets is_active = FALSE) within current tenant."""
    try:
        service.delete_student(
            session=session,
            current_markaz_id=tenant.id,
            student_id=student_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except StudentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
