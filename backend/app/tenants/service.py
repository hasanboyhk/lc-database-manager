from __future__ import annotations

from .host import extract_subdomain_from_host
from .models import (
    Tenant,
    TenantAlreadyExistsError,
    TenantNotFoundError,
    TenantSlugError,
    validate_slug,
)
from .repository import TenantRepository


class TenantService:
    def __init__(self, repo: TenantRepository, base_domain: str | None = None) -> None:
        self._repo = repo
        self._base_domain = base_domain

    def create_tenant(self, slug: str, name: str) -> Tenant:
        normalized_slug = validate_slug(slug)
        cleaned_name = name.strip()
        if len(cleaned_name) < 2 or len(cleaned_name) > 255:
            raise TenantSlugError("Markaz nomi 2 dan 255 belgigacha bo'lishi kerak.")

        if self._repo.get_by_slug(normalized_slug) is not None:
            raise TenantAlreadyExistsError(
                f"'{normalized_slug}' subdomeni allaqachon mavjud."
            )

        return self._repo.create(slug=normalized_slug, name=cleaned_name)

    def resolve_tenant_from_host(self, host: str) -> Tenant | None:
        """Resolve tenant exclusively from the Host header.

        Returns None for the root platform domain (BASE_DOMAIN).
        Raises TenantNotFoundError if subdomain does not match an active tenant.
        """
        slug = extract_subdomain_from_host(host, base_domain=self._base_domain)
        if slug is None:
            return None

        tenant = self._repo.get_by_slug(slug)
        if tenant is None or not tenant.is_active:
            raise TenantNotFoundError(f"'{slug}' markazi topilmadi yoki faol emas.")
        return tenant

    def require_tenant_from_host(self, host: str) -> Tenant:
        tenant = self.resolve_tenant_from_host(host)
        if tenant is None:
            raise TenantNotFoundError("Bu amal uchun markaz subdomeni talab qilinadi.")
        return tenant

    def require_root_domain(self, host: str) -> None:
        """Ensure request targets only the root platform domain (BASE_DOMAIN)."""
        from .models import InvalidHostError

        slug = extract_subdomain_from_host(host, base_domain=self._base_domain)
        if slug is not None:
            raise InvalidHostError(
                "Bu amal faqat asosiy platforma domenida bajarilishi mumkin."
            )

    def get_by_id(self, tenant_id: int) -> Tenant | None:
        return self._repo.get_by_id(tenant_id)
