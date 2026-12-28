from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

MAX_NOTE_LENGTH = 500


class AttendanceStatus(str, Enum):
    PRESENT = "present"
    ABSENT = "absent"
    LATE = "late"
    EXCUSED = "excused"


class AttendanceError(Exception):
    """Base error for attendance operations."""


class AttendanceValidationError(AttendanceError):
    """Raised when attendance input fails validation."""


class AttendanceNotFoundError(AttendanceError):
    """Raised when attendance, group, or enrolled student is not found in tenant."""


class AttendanceConflictError(AttendanceError):
    """Raised when duplicate attendance exists for same group/student/date."""


@dataclass(frozen=True)
class Attendance:
    id: int
    markaz_id: int
    group_id: int
    student_id: int
    attendance_date: date
    status: AttendanceStatus
    note: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


def validate_note(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise AttendanceValidationError("Izoh matn bo'lishi kerak.")
    cleaned = value.strip()
    if len(cleaned) > MAX_NOTE_LENGTH:
        raise AttendanceValidationError(f"Izoh {MAX_NOTE_LENGTH} belgidan oshmasligi kerak.")
    return cleaned or None
