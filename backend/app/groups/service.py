from __future__ import annotations

from ..auth.models import CrossTenantAccessError, ForbiddenError, Role, SessionData
from .models import (
    Group,
    GroupNotFoundError,
    GroupStudent,
    validate_description,
    validate_group_name,
)
from .repository import GroupRepository

READ_ROLES = frozenset({Role.SUPERADMIN, Role.MARKAZ_ADMIN, Role.OQITUVCHI})
WRITE_ROLES = frozenset({Role.SUPERADMIN, Role.MARKAZ_ADMIN})


class GroupService:
    def __init__(self, repo: GroupRepository) -> None:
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

    def create_group(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        name: str,
        description: str | None = None,
    ) -> Group:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        clean_name = validate_group_name(name)
        clean_description = validate_description(description)
        return self._repo.create(
            markaz_id=current_markaz_id,
            name=clean_name,
            description=clean_description,
        )

    def list_groups(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        include_inactive: bool = False,
    ) -> list[Group]:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, READ_ROLES)
        return self._repo.list_groups(
            markaz_id=current_markaz_id,
            include_inactive=include_inactive,
        )

    def get_group(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        group_id: int,
    ) -> Group:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, READ_ROLES)
        group = self._repo.get_by_id(markaz_id=current_markaz_id, group_id=group_id)
        if group is None:
            raise GroupNotFoundError("Guruh topilmadi.")
        return group

    def update_group(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        group_id: int,
        name: str | None = None,
        description: str | None = None,
        is_active: bool | None = None,
    ) -> Group:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        clean_name = validate_group_name(name) if name is not None else None
        clean_description = (
            validate_description(description) if description is not None else None
        )
        updated = self._repo.update(
            markaz_id=current_markaz_id,
            group_id=group_id,
            name=clean_name,
            description=clean_description,
            is_active=is_active,
        )
        if updated is None:
            raise GroupNotFoundError("Guruh topilmadi.")
        return updated

    def delete_group(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        group_id: int,
    ) -> None:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)
        deleted = self._repo.soft_delete(markaz_id=current_markaz_id, group_id=group_id)
        if not deleted:
            raise GroupNotFoundError("Guruh topilmadi.")

    def add_student_to_group(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        group_id: int,
        student_id: int,
    ) -> GroupStudent:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        group = self._repo.get_by_id(markaz_id=current_markaz_id, group_id=group_id)
        if group is None or not group.is_active:
            raise GroupNotFoundError("Guruh topilmadi.")

        if not self._repo.student_exists(
            markaz_id=current_markaz_id,
            student_id=student_id,
        ):
            raise GroupNotFoundError("O'quvchi topilmadi.")

        return self._repo.add_student(
            markaz_id=current_markaz_id,
            group_id=group_id,
            student_id=student_id,
        )

    def remove_student_from_group(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        group_id: int,
        student_id: int,
    ) -> None:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        removed = self._repo.remove_student(
            markaz_id=current_markaz_id,
            group_id=group_id,
            student_id=student_id,
        )
        if not removed:
            raise GroupNotFoundError("O'quvchi ushbu guruhda topilmadi.")

    def list_group_students(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        group_id: int,
    ) -> list[GroupStudent]:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, READ_ROLES)

        group = self._repo.get_by_id(markaz_id=current_markaz_id, group_id=group_id)
        if group is None:
            raise GroupNotFoundError("Guruh topilmadi.")

        return self._repo.list_students(
            markaz_id=current_markaz_id,
            group_id=group_id,
        )
