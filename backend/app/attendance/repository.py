from __future__ import annotations

from datetime import date
from typing import Any, Protocol

from .models import Attendance, AttendanceConflictError, AttendanceStatus


class AttendanceRepository(Protocol):
    """All attendance operations MUST be scoped to markaz_id."""

    def student_in_group(
        self,
        *,
        markaz_id: int,
        group_id: int,
        student_id: int,
    ) -> bool:
        ...

    def create(
        self,
        *,
        markaz_id: int,
        group_id: int,
        student_id: int,
        attendance_date: date,
        status: AttendanceStatus,
        note: str | None = None,
    ) -> Attendance:
        ...

    def list_attendance(
        self,
        *,
        markaz_id: int,
        group_id: int | None = None,
        student_id: int | None = None,
        attendance_date: date | None = None,
    ) -> list[Attendance]:
        ...

    def get_by_id(self, *, markaz_id: int, attendance_id: int) -> Attendance | None:
        ...

    def update(
        self,
        *,
        markaz_id: int,
        attendance_id: int,
        status: AttendanceStatus | None = None,
        note: str | None = None,
    ) -> Attendance | None:
        ...

    def delete(self, *, markaz_id: int, attendance_id: int) -> bool:
        ...


class PostgresAttendanceRepository:
    """Parameterized PostgreSQL repository enforcing markaz_id on every query."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def student_in_group(
        self,
        *,
        markaz_id: int,
        group_id: int,
        student_id: int,
    ) -> bool:
        sql = """
            SELECT gs.student_id
            FROM group_students gs
            INNER JOIN groups g
                ON g.markaz_id = gs.markaz_id AND g.id = gs.group_id
            INNER JOIN students s
                ON s.markaz_id = gs.markaz_id AND s.id = gs.student_id
            WHERE gs.markaz_id = %s
              AND gs.group_id = %s
              AND gs.student_id = %s
              AND g.is_active = TRUE
              AND s.is_active = TRUE
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, group_id, student_id))
            row = cur.fetchone()
        return row is not None

    def create(
        self,
        *,
        markaz_id: int,
        group_id: int,
        student_id: int,
        attendance_date: date,
        status: AttendanceStatus,
        note: str | None = None,
    ) -> Attendance:
        sql = """
            INSERT INTO attendance (
                markaz_id, group_id, student_id, attendance_date, status, note
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, markaz_id, group_id, student_id, attendance_date,
                      status, note, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            try:
                cur.execute(
                    sql,
                    (markaz_id, group_id, student_id, attendance_date, status.value, note),
                )
            except Exception as exc:
                if exc.__class__.__name__ == "UniqueViolation":
                    raise AttendanceConflictError(
                        "Ushbu sana uchun o'quvchi davomati allaqachon qayd etilgan."
                    ) from exc
                raise
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_attendance(row)

    def list_attendance(
        self,
        *,
        markaz_id: int,
        group_id: int | None = None,
        student_id: int | None = None,
        attendance_date: date | None = None,
    ) -> list[Attendance]:
        clauses = ["markaz_id = %s"]
        params: list[Any] = [markaz_id]

        if group_id is not None:
            clauses.append("group_id = %s")
            params.append(group_id)
        if student_id is not None:
            clauses.append("student_id = %s")
            params.append(student_id)
        if attendance_date is not None:
            clauses.append("attendance_date = %s")
            params.append(attendance_date)

        where_sql = " AND ".join(clauses)
        sql = (
            "SELECT id, markaz_id, group_id, student_id, attendance_date, "
            "status, note, created_at, updated_at "
            "FROM attendance "
            f"WHERE {where_sql} "
            "ORDER BY attendance_date DESC, id DESC"
        )
        with self._conn.cursor() as cur:
            cur.execute(sql, tuple(params))
            rows = cur.fetchall()
        return [self._row_to_attendance(row) for row in rows]

    def get_by_id(self, *, markaz_id: int, attendance_id: int) -> Attendance | None:
        sql = """
            SELECT id, markaz_id, group_id, student_id, attendance_date,
                   status, note, created_at, updated_at
            FROM attendance
            WHERE markaz_id = %s AND id = %s
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, attendance_id))
            row = cur.fetchone()
        return self._row_to_attendance(row) if row is not None else None

    def update(
        self,
        *,
        markaz_id: int,
        attendance_id: int,
        status: AttendanceStatus | None = None,
        note: str | None = None,
    ) -> Attendance | None:
        sql = """
            UPDATE attendance
            SET status = COALESCE(%s, status),
                note = COALESCE(%s, note),
                updated_at = NOW()
            WHERE markaz_id = %s AND id = %s
            RETURNING id, markaz_id, group_id, student_id, attendance_date,
                      status, note, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            cur.execute(
                sql,
                (
                    status.value if status is not None else None,
                    note,
                    markaz_id,
                    attendance_id,
                ),
            )
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_attendance(row) if row is not None else None

    def delete(self, *, markaz_id: int, attendance_id: int) -> bool:
        sql = """
            DELETE FROM attendance
            WHERE markaz_id = %s AND id = %s
            RETURNING id
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, attendance_id))
            row = cur.fetchone()
        self._conn.commit()
        return row is not None

    @staticmethod
    def _row_to_attendance(row: Any) -> Attendance:
        return Attendance(
            id=int(row[0]),
            markaz_id=int(row[1]),
            group_id=int(row[2]),
            student_id=int(row[3]),
            attendance_date=row[4],
            status=AttendanceStatus(row[5]),
            note=row[6],
            created_at=row[7],
            updated_at=row[8],
        )
