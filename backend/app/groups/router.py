from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from ..auth.models import CrossTenantAccessError, ForbiddenError, SessionData
from ..auth.router import get_current_session
from ..tenants.models import Tenant
from ..tenants.router import get_current_tenant
from .models import (
    Group,
    GroupMemberExistsError,
    GroupNotFoundError,
    GroupStudent,
    GroupValidationError,
)
from .service import GroupService

router = APIRouter(prefix="/groups", tags=["groups"])


class CreateGroupRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)


class UpdateGroupRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None


class GroupResponse(BaseModel):
    id: int
    markaz_id: int
    name: str
    description: str | None = None
    is_active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class GroupStudentResponse(BaseModel):
    markaz_id: int
    group_id: int
    student_id: int
    first_name: str
    last_name: str
    phone: str
    is_active: bool
    joined_at: datetime | None = None


def _to_group_response(group: Group) -> GroupResponse:
    return GroupResponse(
        id=group.id,
        markaz_id=group.markaz_id,
        name=group.name,
        description=group.description,
        is_active=group.is_active,
        created_at=group.created_at,
        updated_at=group.updated_at,
    )


def _to_member_response(member: GroupStudent) -> GroupStudentResponse:
    return GroupStudentResponse(
        markaz_id=member.markaz_id,
        group_id=member.group_id,
        student_id=member.student_id,
        first_name=member.first_name,
        last_name=member.last_name,
        phone=member.phone,
        is_active=member.is_active,
        joined_at=member.joined_at,
    )


def get_group_service() -> GroupService:
    """Dependency placeholder wired by backend/app/main.py."""
    raise RuntimeError("GroupService dependency sozlanmagan.")


@router.post("", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
def create_group(
    payload: CreateGroupRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: GroupService = Depends(get_group_service),
) -> GroupResponse:
    try:
        group = service.create_group(
            session=session,
            current_markaz_id=tenant.id,
            name=payload.name,
            description=payload.description,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except GroupValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    return _to_group_response(group)


@router.get("", response_model=list[GroupResponse])
def list_groups(
    include_inactive: bool = False,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: GroupService = Depends(get_group_service),
) -> list[GroupResponse]:
    try:
        groups = service.list_groups(
            session=session,
            current_markaz_id=tenant.id,
            include_inactive=include_inactive,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    return [_to_group_response(g) for g in groups]


@router.get("/{group_id}", response_model=GroupResponse)
def get_group(
    group_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: GroupService = Depends(get_group_service),
) -> GroupResponse:
    try:
        group = service.get_group(
            session=session,
            current_markaz_id=tenant.id,
            group_id=group_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except GroupNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_group_response(group)


@router.patch("/{group_id}", response_model=GroupResponse)
def update_group(
    group_id: int,
    payload: UpdateGroupRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: GroupService = Depends(get_group_service),
) -> GroupResponse:
    try:
        group = service.update_group(
            session=session,
            current_markaz_id=tenant.id,
            group_id=group_id,
            name=payload.name,
            description=payload.description,
            is_active=payload.is_active,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except GroupValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except GroupNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_group_response(group)


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(
    group_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: GroupService = Depends(get_group_service),
) -> None:
    try:
        service.delete_group(
            session=session,
            current_markaz_id=tenant.id,
            group_id=group_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except GroupNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post(
    "/{group_id}/students/{student_id}",
    response_model=GroupStudentResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_student_to_group(
    group_id: int,
    student_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: GroupService = Depends(get_group_service),
) -> GroupStudentResponse:
    try:
        member = service.add_student_to_group(
            session=session,
            current_markaz_id=tenant.id,
            group_id=group_id,
            student_id=student_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except GroupNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except GroupMemberExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return _to_member_response(member)


@router.delete(
    "/{group_id}/students/{student_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_student_from_group(
    group_id: int,
    student_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: GroupService = Depends(get_group_service),
) -> None:
    try:
        service.remove_student_from_group(
            session=session,
            current_markaz_id=tenant.id,
            group_id=group_id,
            student_id=student_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except GroupNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get("/{group_id}/students", response_model=list[GroupStudentResponse])
def list_group_students(
    group_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: GroupService = Depends(get_group_service),
) -> list[GroupStudentResponse]:
    try:
        members = service.list_group_students(
            session=session,
            current_markaz_id=tenant.id,
            group_id=group_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except GroupNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return [_to_member_response(m) for m in members]
