from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

RESERVED_SLUGS = frozenset({
    "www",
    "api",
    "admin",
    "app",
    "mail",
    "ftp",
    "static",
    "assets",
    "cdn",
    "status",
    "auth",
})


class TenantError(Exception):
    """Base error for tenant operations."""


class InvalidHostError(TenantError):
    """Raised when Host header is missing, malformed, or outside BASE_DOMAIN."""


class TenantSlugError(TenantError):
    """Raised when tenant slug is invalid or reserved."""


class TenantNotFoundError(TenantError):
    """Raised when no active tenant matches the resolved host/id."""


class TenantAlreadyExistsError(TenantError):
    """Raised when a tenant with the same slug already exists."""


@dataclass(frozen=True)
class Tenant:
    id: int
    slug: str
    name: str
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


def validate_slug(slug: str) -> str:
    normalized = slug.strip().lower()
    if not normalized or not SLUG_RE.match(normalized):
        raise TenantSlugError(
            "Subdomen faqat kichik lotin harflari, raqamlar va '-' dan iborat bo'lishi kerak."
        )
    if normalized in RESERVED_SLUGS:
        raise TenantSlugError(f"'{normalized}' subdomeni band qilingan.")
    return normalized
