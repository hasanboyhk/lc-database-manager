from __future__ import annotations

from datetime import date

from ..auth.models import CrossTenantAccessError, ForbiddenError, Role, SessionData
from .models import (
    Attendance,
    AttendanceNotFoundError,
    AttendanceStatus,
    validate_note,
)
from .repository import AttendanceRepository

ATTENDANCE_ROLES = frozenset({Role.SUPERADMIN, Role.MARKAZ_ADMIN, Role.OQITUVCHI})


class AttendanceService:
    def __init__(self, repo: AttendanceRepository) -> None:
        self._repo = repo

    @staticmethod
    def _assert_same_tenant(session: SessionData, current_markaz_id: int) -> None:
        if session.markaz_id != int(current_markaz_id):
            raise CrossTenantAccessError(
                "Boshqa o'quv markazi ma'lumotlariga kirish taqiqlanadi."
            )

    @staticmethod
    def _require_role(session: SessionData) -> None:
        if session.role not in ATTENDANCE_ROLES:
            raise ForbiddenError("Bu amal uchun ruxsatingiz yetarli emas.")

    def create_attendance(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        group_id: int,
        student_id: int,
        attendance_date: date,
        status: AttendanceStatus,
        note: str | None = None,
    ) -> Attendance:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session)

        clean_note = validate_note(note)
        if not self._repo.student_in_group(
            markaz_id=current_markaz_id,
            group_id=group_id,
            student_id=student_id,
        ):
            raise AttendanceNotFoundError(
                "O'quvchi ushbu markaz guruhiga biriktirilmagan yoki topilmadi."
            )

        return self._repo.create(
            markaz_id=current_markaz_id,
            group_id=group_id,
            student_id=student_id,
            attendance_date=attendance_date,
            status=status,
            note=clean_note,
        )

    def list_attendance(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        group_id: int | None = None,
        student_id: int | None = None,
        attendance_date: date | None = None,
    ) -> list[Attendance]:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session)

        return self._repo.list_attendance(
            markaz_id=current_markaz_id,
            group_id=group_id,
            student_id=student_id,
            attendance_date=attendance_date,
        )

    def get_attendance(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        attendance_id: int,
    ) -> Attendance:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session)

        record = self._repo.get_by_id(
            markaz_id=current_markaz_id,
            attendance_id=attendance_id,
        )
        if record is None:
            raise AttendanceNotFoundError("Davomat yozuvi topilmadi.")
        return record

    def update_attendance(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        attendance_id: int,
        status: AttendanceStatus | None = None,
        note: str | None = None,
    ) -> Attendance:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session)

        clean_note = validate_note(note) if note is not None else None
        updated = self._repo.update(
            markaz_id=current_markaz_id,
            attendance_id=attendance_id,
            status=status,
            note=clean_note,
        )
        if updated is None:
            raise AttendanceNotFoundError("Davomat yozuvi topilmadi.")
        return updated

    def delete_attendance(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        attendance_id: int,
    ) -> None:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session)

        deleted = self._repo.delete(
            markaz_id=current_markaz_id,
            attendance_id=attendance_id,
        )
        if not deleted:
            raise AttendanceNotFoundError("Davomat yozuvi topilmadi.")
