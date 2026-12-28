from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

PHONE_RE = re.compile(r"^\+?[0-9]{7,15}$")
PHONE_STRIP_RE = re.compile(r"[\s\-()]+")
MAX_NAME_LENGTH = 100


class StudentError(Exception):
    """Base error for student operations."""


class StudentValidationError(StudentError):
    """Raised when student input fails validation."""


class StudentNotFoundError(StudentError):
    """Raised when student is not found within the current tenant."""


@dataclass(frozen=True)
class Student:
    id: int
    markaz_id: int
    first_name: str
    last_name: str
    phone: str
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


def validate_name(value: str, field_label: str) -> str:
    if not isinstance(value, str):
        raise StudentValidationError(f"{field_label} matn bo'lishi kerak.")
    cleaned = value.strip()
    if not cleaned:
        raise StudentValidationError(f"{field_label} bo'sh bo'lmasligi kerak.")
    if len(cleaned) > MAX_NAME_LENGTH:
        raise StudentValidationError(
            f"{field_label} {MAX_NAME_LENGTH} belgidan oshmasligi kerak."
        )
    return cleaned


def validate_phone(value: str) -> str:
    if not isinstance(value, str):
        raise StudentValidationError("Telefon raqami matn bo'lishi kerak.")
    normalized = PHONE_STRIP_RE.sub("", value.strip())
    if not PHONE_RE.match(normalized):
        raise StudentValidationError(
            "Telefon raqami noto'g'ri (masalan: +998901234567, 7-15 raqam)."
        )
    return normalized
