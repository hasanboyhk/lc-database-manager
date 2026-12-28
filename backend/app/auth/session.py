from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

from .models import CrossTenantAccessError, Role, SessionData, SessionError

DEFAULT_COOKIE_NAME = "osson_session"
DEFAULT_TTL_SECONDS = 60 * 60 * 12  # 12 hours


def get_secret_key() -> str:
    """Read SECRET_KEY from environment variables. Never hardcoded."""
    secret = os.environ.get("SECRET_KEY", "").strip()
    if len(secret) < 16:
        raise SessionError(
            "SECRET_KEY muhit o'zgaruvchisi belgilanmagan yoki juda qisqa (kamida 16 belgi)."
        )
    return secret


def get_cookie_name() -> str:
    return os.environ.get("SESSION_COOKIE_NAME", DEFAULT_COOKIE_NAME).strip() or DEFAULT_COOKIE_NAME


def get_session_ttl_seconds() -> int:
    raw = (os.environ.get("SESSION_TTL_SECONDS") or str(DEFAULT_TTL_SECONDS)).strip()
    try:
        ttl = int(raw)
    except ValueError as exc:
        raise SessionError("SESSION_TTL_SECONDS butun son bo'lishi kerak.") from exc
    if ttl <= 0:
        raise SessionError("SESSION_TTL_SECONDS musbat son bo'lishi kerak.")
    return ttl


def get_cookie_secure() -> bool:
    raw = os.environ.get("SESSION_COOKIE_SECURE", "true").strip().lower()
    return raw not in {"0", "false", "no"}


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


def _sign(payload_b64: str, secret_key: str) -> str:
    digest = hmac.new(
        secret_key.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return _b64url_encode(digest)


def create_session_token(
    *,
    user_id: int,
    markaz_id: int,
    role: Role,
    secret_key: str | None = None,
    ttl_seconds: int | None = None,
    now: int | None = None,
    version: int = 0,
) -> str:
    """Create an HMAC-SHA256 signed session token bound to a specific markaz_id."""
    secret = secret_key if secret_key is not None else get_secret_key()
    ttl = ttl_seconds if ttl_seconds is not None else get_session_ttl_seconds()
    issued_at = int(now if now is not None else time.time())
    expires_at = issued_at + ttl

    payload = {
        "uid": int(user_id),
        "mid": int(markaz_id),
        "role": role.value if isinstance(role, Role) else str(role),
        "iat": issued_at,
        "exp": expires_at,
        "ver": version,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    signature = _sign(payload_b64, secret)
    return f"{payload_b64}.{signature}"


def verify_session_token(
    token: str,
    *,
    expected_markaz_id: int,
    secret_key: str | None = None,
    now: int | None = None,
) -> SessionData:
    """Verify signature, expiration, and strict tenant (markaz_id) binding."""
    if not token or "." not in token:
        raise SessionError("Sessiya tokeni yo'q yoki noto'g'ri.")

    parts = token.split(".")
    if len(parts) != 2:
        raise SessionError("Sessiya tokeni formati noto'g'ri.")

    payload_b64, received_sig = parts
    secret = secret_key if secret_key is not None else get_secret_key()
    expected_sig = _sign(payload_b64, secret)

    if not hmac.compare_digest(received_sig, expected_sig):
        raise SessionError("Sessiya imzosi noto'g'ri.")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        user_id = int(payload["uid"])
        markaz_id = int(payload["mid"])
        role = Role(payload["role"])
        issued_at = int(payload["iat"])
        expires_at = int(payload["exp"])
        version = int(payload.get("ver", 0))
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise SessionError("Sessiya ma'lumotlari buzilgan.") from exc

    current_time = int(now if now is not None else time.time())
    if current_time >= expires_at:
        raise SessionError("Sessiya muddati tugagan.")

    if markaz_id != int(expected_markaz_id):
        raise CrossTenantAccessError(
            "Bu sessiya boshqa o'quv markaziga tegishli."
        )

    return SessionData(
        user_id=user_id,
        markaz_id=markaz_id,
        role=role,
        issued_at=issued_at,
        expires_at=expires_at,
        version=version,
    )
