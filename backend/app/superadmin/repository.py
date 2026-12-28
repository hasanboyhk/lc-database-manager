from __future__ import annotations

import json
from typing import Any, Protocol

from ..attendance.models import Attendance, AttendanceStatus
from ..auth.repository import PlatformAdminRepository
from ..groups.models import Group
from ..payments.models import Payment, PaymentStatus
from ..students.models import Student
from ..tenants.models import Tenant
from .models import AuditLog, sanitize_metadata


class SuperadminRepository(Protocol):
    def insert_audit_log(
        self,
        *,
        actor_user_id: int | None,
        actor_role: str,
        markaz_id: int | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditLog:
        ...

    def list_audit_logs(
        self,
        *,
        markaz_id: int | None = None,
        limit: int = 100,
    ) -> list[AuditLog]:
        ...

    def list_tenants(self) -> list[Tenant]:
        ...

    def tenant_exists(self, *, markaz_id: int) -> bool:
        ...

    def list_tenant_students(self, *, markaz_id: int) -> list[Student]:
        ...

    def list_tenant_groups(self, *, markaz_id: int) -> list[Group]:
        ...

    def list_tenant_payments(self, *, markaz_id: int) -> list[Payment]:
        ...

    def list_tenant_attendance(self, *, markaz_id: int) -> list[Attendance]:
        ...


class PostgresSuperadminRepository(SuperadminRepository, PlatformAdminRepository):
    """Parameterized PostgreSQL repository for audited superadmin inspection."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def insert_audit_log(
        self,
        *,
        actor_user_id: int | None,
        actor_role: str,
        markaz_id: int | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditLog:
        safe_meta = sanitize_metadata(metadata)
        sql = """
            INSERT INTO audit_logs (
                actor_user_id, actor_role, markaz_id, action,
                resource_type, resource_id, metadata
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
            RETURNING id, actor_user_id, actor_role, markaz_id,
                      action, resource_type, resource_id, metadata, created_at
        """
        with self._conn.cursor() as cur:
            cur.execute(
                sql,
                (
                    actor_user_id,
                    actor_role,
                    markaz_id,
                    action,
                    resource_type,
                    resource_id,
                    json.dumps(safe_meta),
                ),
            )
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_audit(row)

    def list_audit_logs(
        self,
        *,
        markaz_id: int | None = None,
        limit: int = 100,
    ) -> list[AuditLog]:
        bounded_limit = max(1, min(int(limit), 500))
        if markaz_id is not None:
            sql = """
                SELECT id, actor_user_id, actor_role, markaz_id,
                       action, resource_type, resource_id, metadata, created_at
                FROM audit_logs
                WHERE markaz_id = %s
                ORDER BY created_at DESC, id DESC
                LIMIT %s
            """
            params: tuple[Any, ...] = (markaz_id, bounded_limit)
        else:
            sql = """
                SELECT id, actor_user_id, actor_role, markaz_id,
                       action, resource_type, resource_id, metadata, created_at
                FROM audit_logs
                ORDER BY created_at DESC, id DESC
                LIMIT %s
            """
            params = (bounded_limit,)
        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return [self._row_to_audit(r) for r in rows]

    def list_tenants(self) -> list[Tenant]:
        sql = """
            SELECT id, slug, name, is_active, created_at, updated_at
            FROM tenants
            ORDER BY id ASC
        """
        with self._conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()
        return [
            Tenant(
                id=int(r[0]),
                slug=r[1],
                name=r[2],
                is_active=bool(r[3]),
                created_at=r[4],
                updated_at=r[5],
            )
            for r in rows
        ]

    def tenant_exists(self, *, markaz_id: int) -> bool:
        sql = "SELECT id FROM tenants WHERE id = %s"
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id,))
            row = cur.fetchone()
        return row is not None

    def list_tenant_students(self, *, markaz_id: int) -> list[Student]:
        sql = """
            SELECT id, markaz_id, first_name, last_name, phone,
                   is_active, created_at, updated_at
            FROM students
            WHERE markaz_id = %s
            ORDER BY id ASC
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id,))
            rows = cur.fetchall()
        return [
            Student(
                id=int(r[0]),
                markaz_id=int(r[1]),
                first_name=r[2],
                last_name=r[3],
                phone=r[4],
                is_active=bool(r[5]),
                created_at=r[6],
                updated_at=r[7],
            )
            for r in rows
        ]

    def list_tenant_groups(self, *, markaz_id: int) -> list[Group]:
        sql = """
            SELECT id, markaz_id, name, description,
                   is_active, created_at, updated_at
            FROM groups
            WHERE markaz_id = %s
            ORDER BY id ASC
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id,))
            rows = cur.fetchall()
        return [
            Group(
                id=int(r[0]),
                markaz_id=int(r[1]),
                name=r[2],
                description=r[3],
                is_active=bool(r[4]),
                created_at=r[5],
                updated_at=r[6],
            )
            for r in rows
        ]

    def list_tenant_payments(self, *, markaz_id: int) -> list[Payment]:
        sql = """
            SELECT id, markaz_id, student_id, amount, currency, paid_at,
                   status, note, created_at, updated_at
            FROM payments
            WHERE markaz_id = %s
            ORDER BY paid_at DESC, id DESC
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id,))
            rows = cur.fetchall()
        return [
            Payment(
                id=int(r[0]),
                markaz_id=int(r[1]),
                student_id=int(r[2]),
                amount=r[3],
                currency=r[4],
                paid_at=r[5],
                status=PaymentStatus(r[6]),
                note=r[7],
                created_at=r[8],
                updated_at=r[9],
            )
            for r in rows
        ]

    def list_tenant_attendance(self, *, markaz_id: int) -> list[Attendance]:
        sql = """
            SELECT id, markaz_id, group_id, student_id, attendance_date,
                   status, note, created_at, updated_at
            FROM attendance
            WHERE markaz_id = %s
            ORDER BY attendance_date DESC, id DESC
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id,))
            rows = cur.fetchall()
        return [
            Attendance(
                id=int(r[0]),
                markaz_id=int(r[1]),
                group_id=int(r[2]),
                student_id=int(r[3]),
                attendance_date=r[4],
                status=AttendanceStatus(r[5]),
                note=r[6],
                created_at=r[7],
                updated_at=r[8],
            )
            for r in rows
        ]

    @staticmethod
    def _row_to_audit(row: Any) -> AuditLog:
        meta = row[7]
        if isinstance(meta, str):
            meta = json.loads(meta)
        return AuditLog(
            id=int(row[0]),
            actor_user_id=int(row[1]) if row[1] is not None else None,
            actor_role=row[2],
            markaz_id=int(row[3]) if row[3] is not None else None,
            action=row[4],
            resource_type=row[5],
            resource_id=row[6],
            metadata=sanitize_metadata(meta if isinstance(meta, dict) else {}),
            created_at=row[8],
        )
