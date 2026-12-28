from __future__ import annotations

import os
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from ..tenants.models import (
    InvalidHostError,
    Tenant,
    TenantAlreadyExistsError,
    TenantSlugError,
)
from ..tenants.router import (
    TenantResponse,
    get_current_tenant,
    get_tenant_service,
    require_platform_admin,
    require_root_platform,
)
from ..tenants.service import TenantService
from .models import (
    AccountLockedError,
    CrossTenantAccessError,
    ForbiddenError,
    InvalidCredentialsError,
    Role,
    SessionData,
    SessionError,
    User,
    UserAlreadyExistsError,
    ValidationError,
)
from .service import AuthService
from .session import get_cookie_name, get_cookie_secure, get_session_ttl_seconds

router = APIRouter(prefix="/auth", tags=["auth"])
SUPERADMIN_COOKIE_NAME = "osson_superadmin_session"


class RegisterTenantRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    slug: str = Field(min_length=1, max_length=63)
    tenant_name: str = Field(min_length=2, max_length=255)
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8, max_length=72)
    email: str | None = Field(default=None, max_length=255)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=72)


class PlatformAdminBootstrapRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8, max_length=72)
    email: str | None = Field(default=None, max_length=255)


class PlatformAdminResponse(BaseModel):
    id: int
    username: str
    email: str | None = None
    is_active: bool


class UserResponse(BaseModel):
    id: int
    markaz_id: int
    username: str
    role: Role
    email: str | None = None
    is_active: bool


class RegisterTenantResponse(BaseModel):
    tenant: TenantResponse
    user: UserResponse


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        markaz_id=user.markaz_id,
        username=user.username,
        role=user.role,
        email=user.email,
        is_active=user.is_active,
    )


def get_auth_service() -> AuthService:
    """Dependency placeholder wired by backend/app/main.py."""
    raise RuntimeError("AuthService dependency sozlanmagan.")


def get_platform_admin_service():
    """Dependency placeholder wired to SuperadminService by main.py."""
    raise RuntimeError("SuperadminService dependency sozlanmagan.")


def get_current_session(
    request: Request,
    tenant: Tenant = Depends(get_current_tenant),
    service: AuthService = Depends(get_auth_service),
) -> SessionData:
    cookie_name = get_cookie_name()
    token = request.cookies.get(cookie_name, "")
    try:
        return service.authenticate_session(
            token=token,
            current_markaz_id=tenant.id,
        )
    except CrossTenantAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except SessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc


def _limit_registrations(request: Request) -> None:
    """Per-IP hourly limit (in memory: enough for a single app process)."""
    limit = int(os.environ.get("REGISTER_LIMIT_PER_HOUR") or "5")
    # X-Real-IP is set by Nginx; the app port must not be public.
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    hits = getattr(request.app.state, "register_hits", None)
    if hits is None:
        hits = request.app.state.register_hits = {}
    now = time.monotonic()
    recent = [t for t in hits.get(ip, []) if now - t < 3600]
    if len(recent) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Juda ko'p ro'yxatdan o'tish urinishi. Keyinroq qayta urinib ko'ring.",
        )
    hits[ip] = recent + [now]


@router.post(
    "/register",
    response_model=RegisterTenantResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterTenantRequest,
    request: Request,
    _root: None = Depends(require_root_platform),
    tenant_service: TenantService = Depends(get_tenant_service),
    service: AuthService = Depends(get_auth_service),
) -> RegisterTenantResponse:
    """Root-domain onboarding: create a new tenant and its first markaz_admin.

    Any client-supplied markaz_id in body or query is ignored.
    """
    _limit_registrations(request)
    host = request.headers.get("host", "")
    try:
        tenant, user = service.register_tenant_and_admin(
            tenant_service=tenant_service,
            host=host,
            slug=payload.slug,
            tenant_name=payload.tenant_name,
            username=payload.username,
            password=payload.password,
            email=payload.email,
        )
    except (InvalidHostError, TenantSlugError, ValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except (TenantAlreadyExistsError, UserAlreadyExistsError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return RegisterTenantResponse(
        tenant=TenantResponse(
            id=tenant.id,
            slug=tenant.slug,
            name=tenant.name,
            is_active=tenant.is_active,
        ),
        user=_to_user_response(user),
    )


@router.post("/login", response_model=UserResponse)
def login(
    payload: LoginRequest,
    response: Response,
    tenant: Tenant = Depends(get_current_tenant),
    service: AuthService = Depends(get_auth_service),
) -> UserResponse:
    try:
        user, token = service.login(
            markaz_id=tenant.id,
            username=payload.username,
            password=payload.password,
        )
    except AccountLockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    # Host-only cookie (no Domain attribute) keeps session bound to tenant subdomain.
    response.set_cookie(
        key=get_cookie_name(),
        value=token,
        max_age=get_session_ttl_seconds(),
        httponly=True,
        secure=get_cookie_secure(),
        samesite="lax",
        path="/",
    )
    return _to_user_response(user)


@router.post(
    "/superadmin/bootstrap",
    response_model=PlatformAdminResponse,
    status_code=status.HTTP_201_CREATED,
)
def bootstrap_superadmin(
    payload: PlatformAdminBootstrapRequest,
    response: Response,
    _root: None = Depends(require_root_platform),
    _platform_key: None = Depends(require_platform_admin),
    service=Depends(get_platform_admin_service),
) -> PlatformAdminResponse:
    """Create the first platform admin once, protected by the platform key."""
    from ..auth.models import UserAlreadyExistsError

    try:
        admin = service.bootstrap_platform_admin(
            username=payload.username,
            password=payload.password,
            email=payload.email,
        )
    except (ValidationError, UserAlreadyExistsError) as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT
            if isinstance(exc, UserAlreadyExistsError)
            else status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    response.set_cookie(
        key=SUPERADMIN_COOKIE_NAME,
        value=service.login_platform_admin(
            username=payload.username, password=payload.password
        )[1],
        max_age=get_session_ttl_seconds(),
        httponly=True,
        secure=get_cookie_secure(),
        samesite="lax",
        path="/",
    )
    return PlatformAdminResponse(id=admin.id, username=admin.username, email=admin.email, is_active=admin.is_active)


@router.post("/superadmin/login", response_model=PlatformAdminResponse)
def login_superadmin(
    payload: LoginRequest,
    request: Request,
    response: Response,
    _root: None = Depends(require_root_platform),
    service=Depends(get_platform_admin_service),
) -> PlatformAdminResponse:
    """Root-domain login for the separate platform admin account."""
    del request
    try:
        admin, token = service.login_platform_admin(
            username=payload.username,
            password=payload.password,
        )
    except AccountLockedError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    response.set_cookie(
        key=SUPERADMIN_COOKIE_NAME,
        value=token,
        max_age=get_session_ttl_seconds(),
        httponly=True,
        secure=get_cookie_secure(),
        samesite="lax",
        path="/",
    )
    return PlatformAdminResponse(id=admin.id, username=admin.username, email=admin.email, is_active=admin.is_active)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    tenant: Tenant = Depends(get_current_tenant),
    service: AuthService = Depends(get_auth_service),
) -> None:
    service.logout(
        token=request.cookies.get(get_cookie_name(), ""),
        current_markaz_id=tenant.id,
    )
    response.delete_cookie(
        key=get_cookie_name(),
        httponly=True,
        secure=get_cookie_secure(),
        samesite="lax",
        path="/",
    )


@router.post("/superadmin/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout_superadmin(
    response: Response, _root: None = Depends(require_root_platform)
) -> None:
    response.delete_cookie(
        key=SUPERADMIN_COOKIE_NAME,
        httponly=True,
        secure=get_cookie_secure(),
        samesite="lax",
        path="/",
    )


@router.get("/me", response_model=UserResponse)
def get_me(
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: AuthService = Depends(get_auth_service),
) -> UserResponse:
    user = service.get_user_for_tenant(
        session=session,
        current_markaz_id=tenant.id,
        target_user_id=session.user_id,
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Foydalanuvchi topilmadi.",
        )
    return _to_user_response(user)


@router.get("/users", response_model=list[UserResponse])
def list_users(
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: AuthService = Depends(get_auth_service),
) -> list[UserResponse]:
    try:
        service.require_role(session, {Role.SUPERADMIN, Role.MARKAZ_ADMIN})
        users = service.list_users_for_tenant(
            session=session,
            current_markaz_id=tenant.id,
        )
    except ForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except CrossTenantAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    return [_to_user_response(u) for u in users]
