from __future__ import annotations

import os

import bcrypt

from .models import ValidationError

MIN_PASSWORD_LENGTH = 8


def _get_bcrypt_rounds() -> int:
    raw = (os.environ.get("BCRYPT_ROUNDS") or "12").strip()
    try:
        rounds = int(raw)
    except ValueError as exc:
        raise ValidationError("BCRYPT_ROUNDS butun son bo'lishi kerak.") from exc
    if rounds < 4 or rounds > 16:
        raise ValidationError("BCRYPT_ROUNDS 4 va 16 oralig'ida bo'lishi kerak.")
    return rounds


def hash_password(plain_password: str, rounds: int | None = None) -> str:
    """Hash a plain text password with bcrypt. Never stores plain text."""
    if not isinstance(plain_password, str) or len(plain_password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"Parol kamida {MIN_PASSWORD_LENGTH} belgidan iborat bo'lishi kerak."
        )
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValidationError("Parol 72 baytdan uzun bo'lmasligi kerak.")

    cost = rounds if rounds is not None else _get_bcrypt_rounds()
    salt = bcrypt.gensalt(rounds=cost)
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain text password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False
