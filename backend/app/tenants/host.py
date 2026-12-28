from __future__ import annotations

import os

from .models import InvalidHostError, TenantSlugError, validate_slug


def get_base_domain() -> str:
    """Read BASE_DOMAIN from environment variables. Never hardcoded."""
    raw = os.environ.get("BASE_DOMAIN", "").strip().lower().rstrip(".")
    if not raw or "." not in raw or " " in raw or "/" in raw or ":" in raw:
        raise InvalidHostError(
            "BASE_DOMAIN muhit o'zgaruvchisi belgilanmagan yoki noto'g'ri."
        )
    return raw


def _normalize_host(host: str) -> str:
    if not host or not isinstance(host, str):
        raise InvalidHostError("Host sarlavhasi bo'sh.")

    cleaned = host.strip().lower()
    if "," in cleaned or "/" in cleaned or " " in cleaned or "@" in cleaned:
        raise InvalidHostError("Host sarlavhasi noto'g'ri formatda.")

    # IPv6 bracket notation is not allowed as a tenant host
    if cleaned.startswith("["):
        raise InvalidHostError("IPv6 Host manzili qo'llab-quvvatlanmaydi.")

    # Strip optional port (e.g. next-lc.example.test:8000)
    if ":" in cleaned:
        hostname, port = cleaned.rsplit(":", 1)
        if not port.isdigit():
            raise InvalidHostError("Host sarlavhasidagi port noto'g'ri.")
        cleaned = hostname

    cleaned = cleaned.rstrip(".")
    if not cleaned:
        raise InvalidHostError("Host sarlavhasi bo'sh.")
    return cleaned


def extract_subdomain_from_host(host: str, base_domain: str | None = None) -> str | None:
    """Resolve tenant subdomain slug strictly from the HTTP Host header.

    Returns:
        None if the request targets the root platform domain (BASE_DOMAIN).
        str slug if the request targets a single-level tenant subdomain.

    Raises:
        InvalidHostError if host is invalid, external, or has nested subdomains.
    """
    resolved_base = (base_domain if base_domain is not None else get_base_domain())
    resolved_base = resolved_base.strip().lower().rstrip(".")
    if not resolved_base or "." not in resolved_base:
        raise InvalidHostError("BASE_DOMAIN noto'g'ri.")

    hostname = _normalize_host(host)

    if hostname == resolved_base:
        return None

    suffix = f".{resolved_base}"
    if not hostname.endswith(suffix):
        raise InvalidHostError("Host sarlavhasi ruxsat etilgan domen tashqarisida.")

    prefix = hostname[: -len(suffix)]
    if not prefix or "." in prefix:
        raise InvalidHostError("Faqat bitta darajali markaz subdomeni qabul qilinadi.")

    try:
        return validate_slug(prefix)
    except TenantSlugError as exc:
        raise InvalidHostError(str(exc)) from exc
