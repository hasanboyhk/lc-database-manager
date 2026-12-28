from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

MAX_GROUP_NAME_LENGTH = 120
MAX_DESCRIPTION_LENGTH = 1000


class GroupError(Exception):
    """Base error for group operations."""


class GroupValidationError(GroupError):
    """Raised when group input fails validation."""


class GroupNotFoundError(GroupError):
    """Raised when group or student is not found within the current tenant."""


class GroupMemberExistsError(GroupError):
    """Raised when student is already assigned to the group."""


@dataclass(frozen=True)
class Group:
    id: int
    markaz_id: int
    name: str
    description: str | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True)
class GroupStudent:
    markaz_id: int
    group_id: int
    student_id: int
    first_name: str
    last_name: str
    phone: str
    is_active: bool = True
    joined_at: datetime | None = None


def validate_group_name(value: str) -> str:
    if not isinstance(value, str):
        raise GroupValidationError("Guruh nomi matn bo'lishi kerak.")
    cleaned = value.strip()
    if not cleaned:
        raise GroupValidationError("Guruh nomi bo'sh bo'lmasligi kerak.")
    if len(cleaned) > MAX_GROUP_NAME_LENGTH:
        raise GroupValidationError(
            f"Guruh nomi {MAX_GROUP_NAME_LENGTH} belgidan oshmasligi kerak."
        )
    return cleaned


def validate_description(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise GroupValidationError("Tavsif matn bo'lishi kerak.")
    cleaned = value.strip()
    if len(cleaned) > MAX_DESCRIPTION_LENGTH:
        raise GroupValidationError(
            f"Tavsif {MAX_DESCRIPTION_LENGTH} belgidan oshmasligi kerak."
        )
    return cleaned or None
