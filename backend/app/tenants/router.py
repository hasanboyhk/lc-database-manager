from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from .models import (
    InvalidHostError,
    Tenant,
    TenantAlreadyExistsError,
    TenantNotFoundError,
    TenantSlugError,
)
from .service import TenantService

router = APIRouter(prefix="/tenants", tags=["tenants"])


class CreateTenantRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    slug: str = Field(min_length=1, max_length=63)
    name: str = Field(min_length=2, max_length=255)


class TenantResponse(BaseModel):
    id: int
    slug: str
    name: str
    is_active: bool


def get_tenant_service() -> TenantService:
    """Dependency placeholder wired by backend/app/main.py."""
    raise RuntimeError("TenantService dependency sozlanmagan.")


def get_current_tenant(
    request: Request,
    service: TenantService = Depends(get_tenant_service),
) -> Tenant:
    """Resolve current tenant strictly from the HTTP Host header.

    Client-supplied markaz_id in body, query, or custom headers is ignored.
    """
    host = request.headers.get("host", "")
    try:
        return service.require_tenant_from_host(host)
    except InvalidHostError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except TenantNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


def require_root_platform(
    request: Request,
    service: TenantService = Depends(get_tenant_service),
) -> None:
    """Allow request only on the root platform domain (BASE_DOMAIN)."""
    host = request.headers.get("host", "")
    try:
        service.require_root_domain(host)
    except InvalidHostError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


def require_platform_admin(request: Request) -> None:
    """Protect direct tenant creation with an env-configured platform admin key."""
    expected_key = os.environ.get("PLATFORM_ADMIN_KEY", "").strip()
    if len(expected_key) < 16:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PLATFORM_ADMIN_KEY muhit o'zgaruvchisi sozlanmagan.",
        )

    provided_key = request.headers.get("x-platform-admin-key", "").strip()
    if not provided_key or not hmac.compare_digest(provided_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu amal uchun platforma admin ruxsati talab qilinadi.",
        )


@router.post("", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
def create_tenant(
    payload: CreateTenantRequest,
    _root: None = Depends(require_root_platform),
    _admin: None = Depends(require_platform_admin),
    service: TenantService = Depends(get_tenant_service),
) -> TenantResponse:
    """Create a tenant from the root platform domain (platform admin only)."""
    try:
        tenant = service.create_tenant(slug=payload.slug, name=payload.name)
    except TenantSlugError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except TenantAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return TenantResponse(
        id=tenant.id,
        slug=tenant.slug,
        name=tenant.name,
        is_active=tenant.is_active,
    )


@router.get("/current", response_model=TenantResponse)
def get_current_tenant_info(
    tenant: Tenant = Depends(get_current_tenant),
) -> TenantResponse:
    return TenantResponse(
        id=tenant.id,
        slug=tenant.slug,
        name=tenant.name,
        is_active=tenant.is_active,
    )
