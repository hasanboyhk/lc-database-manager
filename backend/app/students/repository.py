from __future__ import annotations

from typing import Any, Protocol

from .models import Student


class StudentRepository(Protocol):
    """All student operations MUST be scoped to markaz_id."""

    def create(
        self,
        *,
        markaz_id: int,
        first_name: str,
        last_name: str,
        phone: str,
    ) -> Student:
        ...

    def list_students(
        self,
        *,
        markaz_id: int,
        include_inactive: bool = False,
    ) -> list[Student]:
        ...

    def get_by_id(self, *, markaz_id: int, student_id: int) -> Student | None:
        ...

    def update(
        self,
        *,
        markaz_id: int,
        student_id: int,
        first_name: str | None = None,
        last_name: str | None = None,
        phone: str | None = None,
        is_active: bool | None = None,
    ) -> Student | None:
        ...

    def soft_delete(self, *, markaz_id: int, student_id: int) -> bool:
        ...


class PostgresStudentRepository:
    """Parameterized PostgreSQL repository enforcing markaz_id on every query."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def create(
        self,
        *,
        markaz_id: int,
        first_name: str,
        last_name: str,
        phone: str,
    ) -> Student:
        sql = """
            INSERT INTO students (markaz_id, first_name, last_name, phone)
            VALUES (%s, %s, %s, %s)
            RETURNING id, markaz_id, first_name, last_name, phone,
                      is_active, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, first_name, last_name, phone))
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_student(row)

    def list_students(
        self,
        *,
        markaz_id: int,
        include_inactive: bool = False,
    ) -> list[Student]:
        if include_inactive:
            sql = """
                SELECT id, markaz_id, first_name, last_name, phone,
                       is_active, created_at, updated_at
                FROM students
                WHERE markaz_id = %s
                ORDER BY id ASC
            """
            params: tuple[Any, ...] = (markaz_id,)
        else:
            sql = """
                SELECT id, markaz_id, first_name, last_name, phone,
                       is_active, created_at, updated_at
                FROM students
                WHERE markaz_id = %s AND is_active = TRUE
                ORDER BY id ASC
            """
            params = (markaz_id,)

        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return [self._row_to_student(row) for row in rows]

    def get_by_id(self, *, markaz_id: int, student_id: int) -> Student | None:
        sql = """
            SELECT id, markaz_id, first_name, last_name, phone,
                   is_active, created_at, updated_at
            FROM students
            WHERE markaz_id = %s AND id = %s
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, student_id))
            row = cur.fetchone()
        return self._row_to_student(row) if row is not None else None

    def update(
        self,
        *,
        markaz_id: int,
        student_id: int,
        first_name: str | None = None,
        last_name: str | None = None,
        phone: str | None = None,
        is_active: bool | None = None,
    ) -> Student | None:
        sql = """
            UPDATE students
            SET first_name = COALESCE(%s, first_name),
                last_name = COALESCE(%s, last_name),
                phone = COALESCE(%s, phone),
                is_active = COALESCE(%s, is_active),
                updated_at = NOW()
            WHERE markaz_id = %s AND id = %s
            RETURNING id, markaz_id, first_name, last_name, phone,
                      is_active, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            cur.execute(
                sql,
                (first_name, last_name, phone, is_active, markaz_id, student_id),
            )
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_student(row) if row is not None else None

    def soft_delete(self, *, markaz_id: int, student_id: int) -> bool:
        sql = """
            UPDATE students
            SET is_active = FALSE,
                updated_at = NOW()
            WHERE markaz_id = %s AND id = %s AND is_active = TRUE
            RETURNING id
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, student_id))
            row = cur.fetchone()
        self._conn.commit()
        return row is not None

    @staticmethod
    def _row_to_student(row: Any) -> Student:
        return Student(
            id=int(row[0]),
            markaz_id=int(row[1]),
            first_name=row[2],
            last_name=row[3],
            phone=row[4],
            is_active=bool(row[5]),
            created_at=row[6],
            updated_at=row[7],
        )
