from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

SENSITIVE_KEY_FRAGMENTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
    "authorization",
    "api_key",
    "apikey",
    "private_key",
)


def sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Recursively strip any sensitive keys before writing to audit_logs."""
    if not metadata:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in metadata.items():
        key_lower = str(key).lower()
        if any(fragment in key_lower for fragment in SENSITIVE_KEY_FRAGMENTS):
            continue
        if isinstance(value, dict):
            cleaned[str(key)] = sanitize_metadata(value)
        elif isinstance(value, list):
            cleaned[str(key)] = [
                sanitize_metadata(item) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            cleaned[str(key)] = value
    return cleaned


@dataclass(frozen=True)
class AuditLog:
    id: int
    actor_user_id: int | None
    actor_role: str
    markaz_id: int | None
    action: str
    resource_type: str
    resource_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime | None = None
