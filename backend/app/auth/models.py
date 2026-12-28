from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Role(str, Enum):
    SUPERADMIN = "superadmin"
    MARKAZ_ADMIN = "markaz_admin"
    OQITUVCHI = "oqituvchi"
    OQUVCHI = "oquvchi"


class AuthError(Exception):
    """Base authentication/authorization error."""


class ValidationError(AuthError):
    """Raised when user input fails validation."""


class UserAlreadyExistsError(AuthError):
    """Raised when username already exists within the same tenant."""


class InvalidCredentialsError(AuthError):
    """Raised when username or password is invalid."""


class AccountLockedError(AuthError):
    """Raised when account is temporarily locked due to failed login attempts."""


class SessionError(AuthError):
    """Raised when session token is missing, malformed, tampered, or expired."""


class CrossTenantAccessError(AuthError):
    """Raised when a session for tenant A is used on tenant B."""


class ForbiddenError(AuthError):
    """Raised when role does not have permission for an action."""


@dataclass(frozen=True)
class User:
    id: int
    markaz_id: int
    username: str
    password_hash: str
    role: Role
    email: str | None = None
    failed_login_attempts: int = 0
    locked_until: datetime | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None
    session_version: int = 0


@dataclass(frozen=True)
class PlatformAdmin:
    """Platform-level administrator, intentionally outside tenant users."""

    id: int
    username: str
    password_hash: str
    email: str | None = None
    failed_login_attempts: int = 0
    locked_until: datetime | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True)
class SessionData:
    user_id: int
    markaz_id: int
    role: Role
    issued_at: int
    expires_at: int
    version: int = 0
