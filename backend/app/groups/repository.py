from __future__ import annotations

from typing import Any, Protocol

from .models import Group, GroupMemberExistsError, GroupStudent


class GroupRepository(Protocol):
    """All group operations MUST be scoped to markaz_id."""

    def create(
        self,
        *,
        markaz_id: int,
        name: str,
        description: str | None = None,
    ) -> Group:
        ...

    def list_groups(
        self,
        *,
        markaz_id: int,
        include_inactive: bool = False,
    ) -> list[Group]:
        ...

    def get_by_id(self, *, markaz_id: int, group_id: int) -> Group | None:
        ...

    def update(
        self,
        *,
        markaz_id: int,
        group_id: int,
        name: str | None = None,
        description: str | None = None,
        is_active: bool | None = None,
    ) -> Group | None:
        ...

    def soft_delete(self, *, markaz_id: int, group_id: int) -> bool:
        ...

    def student_exists(self, *, markaz_id: int, student_id: int) -> bool:
        ...

    def add_student(
        self,
        *,
        markaz_id: int,
        group_id: int,
        student_id: int,
    ) -> GroupStudent:
        ...

    def remove_student(
        self,
        *,
        markaz_id: int,
        group_id: int,
        student_id: int,
    ) -> bool:
        ...

    def list_students(
        self,
        *,
        markaz_id: int,
        group_id: int,
    ) -> list[GroupStudent]:
        ...


class PostgresGroupRepository:
    """Parameterized PostgreSQL repository enforcing markaz_id on every query."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def create(
        self,
        *,
        markaz_id: int,
        name: str,
        description: str | None = None,
    ) -> Group:
        sql = """
            INSERT INTO groups (markaz_id, name, description)
            VALUES (%s, %s, %s)
            RETURNING id, markaz_id, name, description,
                      is_active, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, name, description))
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_group(row)

    def list_groups(
        self,
        *,
        markaz_id: int,
        include_inactive: bool = False,
    ) -> list[Group]:
        if include_inactive:
            sql = """
                SELECT id, markaz_id, name, description,
                       is_active, created_at, updated_at
                FROM groups
                WHERE markaz_id = %s
                ORDER BY id ASC
            """
            params: tuple[Any, ...] = (markaz_id,)
        else:
            sql = """
                SELECT id, markaz_id, name, description,
                       is_active, created_at, updated_at
                FROM groups
                WHERE markaz_id = %s AND is_active = TRUE
                ORDER BY id ASC
            """
            params = (markaz_id,)

        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return [self._row_to_group(row) for row in rows]

    def get_by_id(self, *, markaz_id: int, group_id: int) -> Group | None:
        sql = """
            SELECT id, markaz_id, name, description,
                   is_active, created_at, updated_at
            FROM groups
            WHERE markaz_id = %s AND id = %s
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, group_id))
            row = cur.fetchone()
        return self._row_to_group(row) if row is not None else None

    def update(
        self,
        *,
        markaz_id: int,
        group_id: int,
        name: str | None = None,
        description: str | None = None,
        is_active: bool | None = None,
    ) -> Group | None:
        sql = """
            UPDATE groups
            SET name = COALESCE(%s, name),
                description = COALESCE(%s, description),
                is_active = COALESCE(%s, is_active),
                updated_at = NOW()
            WHERE markaz_id = %s AND id = %s
            RETURNING id, markaz_id, name, description,
                      is_active, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (name, description, is_active, markaz_id, group_id))
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_group(row) if row is not None else None

    def soft_delete(self, *, markaz_id: int, group_id: int) -> bool:
        sql = """
            UPDATE groups
            SET is_active = FALSE,
                updated_at = NOW()
            WHERE markaz_id = %s AND id = %s AND is_active = TRUE
            RETURNING id
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, group_id))
            row = cur.fetchone()
        self._conn.commit()
        return row is not None

    def student_exists(self, *, markaz_id: int, student_id: int) -> bool:
        sql = """
            SELECT id
            FROM students
            WHERE markaz_id = %s AND id = %s AND is_active = TRUE
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, student_id))
            row = cur.fetchone()
        return row is not None

    def add_student(
        self,
        *,
        markaz_id: int,
        group_id: int,
        student_id: int,
    ) -> GroupStudent:
        insert_sql = """
            INSERT INTO group_students (markaz_id, group_id, student_id)
            VALUES (%s, %s, %s)
            RETURNING markaz_id, group_id, student_id, joined_at
        """
        student_sql = """
            SELECT first_name, last_name, phone, is_active
            FROM students
            WHERE markaz_id = %s AND id = %s
        """
        with self._conn.cursor() as cur:
            try:
                cur.execute(insert_sql, (markaz_id, group_id, student_id))
            except Exception as exc:
                if exc.__class__.__name__ == "UniqueViolation":
                    raise GroupMemberExistsError(
                        "O'quvchi allaqachon ushbu guruhga qo'shilgan."
                    ) from exc
                raise
            gs_row = cur.fetchone()
            cur.execute(student_sql, (markaz_id, student_id))
            st_row = cur.fetchone()
        self._conn.commit()
        return GroupStudent(
            markaz_id=int(gs_row[0]),
            group_id=int(gs_row[1]),
            student_id=int(gs_row[2]),
            first_name=st_row[0],
            last_name=st_row[1],
            phone=st_row[2],
            is_active=bool(st_row[3]),
            joined_at=gs_row[3],
        )

    def remove_student(
        self,
        *,
        markaz_id: int,
        group_id: int,
        student_id: int,
    ) -> bool:
        sql = """
            DELETE FROM group_students
            WHERE markaz_id = %s AND group_id = %s AND student_id = %s
            RETURNING student_id
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, group_id, student_id))
            row = cur.fetchone()
        self._conn.commit()
        return row is not None

    def list_students(
        self,
        *,
        markaz_id: int,
        group_id: int,
    ) -> list[GroupStudent]:
        sql = """
            SELECT gs.markaz_id, gs.group_id, gs.student_id,
                   s.first_name, s.last_name, s.phone, s.is_active, gs.joined_at
            FROM group_students gs
            INNER JOIN students s
                ON s.markaz_id = gs.markaz_id AND s.id = gs.student_id
            WHERE gs.markaz_id = %s AND gs.group_id = %s
            ORDER BY gs.joined_at ASC, gs.student_id ASC
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, group_id))
            rows = cur.fetchall()
        return [
            GroupStudent(
                markaz_id=int(row[0]),
                group_id=int(row[1]),
                student_id=int(row[2]),
                first_name=row[3],
                last_name=row[4],
                phone=row[5],
                is_active=bool(row[6]),
                joined_at=row[7],
            )
            for row in rows
        ]

    @staticmethod
    def _row_to_group(row: Any) -> Group:
        return Group(
            id=int(row[0]),
            markaz_id=int(row[1]),
            name=row[2],
            description=row[3],
            is_active=bool(row[4]),
            created_at=row[5],
            updated_at=row[6],
        )
