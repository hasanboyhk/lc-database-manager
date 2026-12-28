from __future__ import annotations

from ..auth.models import CrossTenantAccessError, ForbiddenError, Role, SessionData
from .models import (
    Student,
    StudentNotFoundError,
    validate_name,
    validate_phone,
)
from .repository import StudentRepository

READ_ROLES = frozenset({Role.SUPERADMIN, Role.MARKAZ_ADMIN, Role.OQITUVCHI})
WRITE_ROLES = frozenset({Role.SUPERADMIN, Role.MARKAZ_ADMIN})


class StudentService:
    def __init__(self, repo: StudentRepository) -> None:
        self._repo = repo

    @staticmethod
    def _assert_same_tenant(session: SessionData, current_markaz_id: int) -> None:
        if session.markaz_id != int(current_markaz_id):
            raise CrossTenantAccessError(
                "Boshqa o'quv markazi ma'lumotlariga kirish taqiqlanadi."
            )

    @staticmethod
    def _require_role(session: SessionData, allowed_roles: frozenset[Role]) -> None:
        if session.role not in allowed_roles:
            raise ForbiddenError("Bu amal uchun ruxsatingiz yetarli emas.")

    def create_student(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        first_name: str,
        last_name: str,
        phone: str,
    ) -> Student:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        clean_first = validate_name(first_name, "Ism")
        clean_last = validate_name(last_name, "Familiya")
        clean_phone = validate_phone(phone)

        return self._repo.create(
            markaz_id=current_markaz_id,
            first_name=clean_first,
            last_name=clean_last,
            phone=clean_phone,
        )

    def list_students(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        include_inactive: bool = False,
    ) -> list[Student]:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, READ_ROLES)

        return self._repo.list_students(
            markaz_id=current_markaz_id,
            include_inactive=include_inactive,
        )

    def get_student(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        student_id: int,
    ) -> Student:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, READ_ROLES)

        student = self._repo.get_by_id(
            markaz_id=current_markaz_id,
            student_id=student_id,
        )
        if student is None:
            raise StudentNotFoundError("O'quvchi topilmadi.")
        return student

    def update_student(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        student_id: int,
        first_name: str | None = None,
        last_name: str | None = None,
        phone: str | None = None,
        is_active: bool | None = None,
    ) -> Student:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        clean_first = validate_name(first_name, "Ism") if first_name is not None else None
        clean_last = validate_name(last_name, "Familiya") if last_name is not None else None
        clean_phone = validate_phone(phone) if phone is not None else None

        updated = self._repo.update(
            markaz_id=current_markaz_id,
            student_id=student_id,
            first_name=clean_first,
            last_name=clean_last,
            phone=clean_phone,
            is_active=is_active,
        )
        if updated is None:
            raise StudentNotFoundError("O'quvchi topilmadi.")
        return updated

    def delete_student(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        student_id: int,
    ) -> None:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        deleted = self._repo.soft_delete(
            markaz_id=current_markaz_id,
            student_id=student_id,
        )
        if not deleted:
            raise StudentNotFoundError("O'quvchi topilmadi.")
