from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol

from .models import Payment, PaymentStatus


class PaymentRepository(Protocol):
    """All payment operations MUST be scoped to markaz_id."""

    def student_exists(self, *, markaz_id: int, student_id: int) -> bool:
        ...

    def create(
        self,
        *,
        markaz_id: int,
        student_id: int,
        amount: Decimal,
        currency: str,
        paid_at: datetime,
        status: PaymentStatus,
        note: str | None = None,
    ) -> Payment:
        ...

    def list_payments(
        self,
        *,
        markaz_id: int,
        student_id: int | None = None,
        status: PaymentStatus | None = None,
        include_cancelled: bool = False,
    ) -> list[Payment]:
        ...

    def get_by_id(self, *, markaz_id: int, payment_id: int) -> Payment | None:
        ...

    def update(
        self,
        *,
        markaz_id: int,
        payment_id: int,
        amount: Decimal | None = None,
        currency: str | None = None,
        paid_at: datetime | None = None,
        status: PaymentStatus | None = None,
        note: str | None = None,
    ) -> Payment | None:
        ...

    def cancel(self, *, markaz_id: int, payment_id: int) -> bool:
        ...


class PostgresPaymentRepository:
    """Parameterized PostgreSQL repository enforcing markaz_id on every query."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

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

    def create(
        self,
        *,
        markaz_id: int,
        student_id: int,
        amount: Decimal,
        currency: str,
        paid_at: datetime,
        status: PaymentStatus,
        note: str | None = None,
    ) -> Payment:
        sql = """
            INSERT INTO payments (markaz_id, student_id, amount, currency, paid_at, status, note)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, markaz_id, student_id, amount, currency, paid_at,
                      status, note, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            cur.execute(
                sql,
                (markaz_id, student_id, amount, currency, paid_at, status.value, note),
            )
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_payment(row)

    def list_payments(
        self,
        *,
        markaz_id: int,
        student_id: int | None = None,
        status: PaymentStatus | None = None,
        include_cancelled: bool = False,
    ) -> list[Payment]:
        clauses = ["markaz_id = %s"]
        params: list[Any] = [markaz_id]

        if student_id is not None:
            clauses.append("student_id = %s")
            params.append(student_id)
        if status is not None:
            clauses.append("status = %s")
            params.append(status.value)
        elif not include_cancelled:
            clauses.append("status <> 'cancelled'")

        where_sql = " AND ".join(clauses)
        sql = (
            "SELECT id, markaz_id, student_id, amount, currency, paid_at, "
            "status, note, created_at, updated_at "
            "FROM payments "
            f"WHERE {where_sql} "
            "ORDER BY paid_at DESC, id DESC"
        )
        with self._conn.cursor() as cur:
            cur.execute(sql, tuple(params))
            rows = cur.fetchall()
        return [self._row_to_payment(row) for row in rows]

    def get_by_id(self, *, markaz_id: int, payment_id: int) -> Payment | None:
        sql = """
            SELECT id, markaz_id, student_id, amount, currency, paid_at,
                   status, note, created_at, updated_at
            FROM payments
            WHERE markaz_id = %s AND id = %s
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, payment_id))
            row = cur.fetchone()
        return self._row_to_payment(row) if row is not None else None

    def update(
        self,
        *,
        markaz_id: int,
        payment_id: int,
        amount: Decimal | None = None,
        currency: str | None = None,
        paid_at: datetime | None = None,
        status: PaymentStatus | None = None,
        note: str | None = None,
    ) -> Payment | None:
        sql = """
            UPDATE payments
            SET amount = COALESCE(%s, amount),
                currency = COALESCE(%s, currency),
                paid_at = COALESCE(%s, paid_at),
                status = COALESCE(%s, status),
                note = COALESCE(%s, note),
                updated_at = NOW()
            WHERE markaz_id = %s AND id = %s
            RETURNING id, markaz_id, student_id, amount, currency, paid_at,
                      status, note, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            cur.execute(
                sql,
                (
                    amount,
                    currency,
                    paid_at,
                    status.value if status is not None else None,
                    note,
                    markaz_id,
                    payment_id,
                ),
            )
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_payment(row) if row is not None else None

    def cancel(self, *, markaz_id: int, payment_id: int) -> bool:
        sql = """
            UPDATE payments
            SET status = 'cancelled',
                updated_at = NOW()
            WHERE markaz_id = %s AND id = %s AND status <> 'cancelled'
            RETURNING id
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, payment_id))
            row = cur.fetchone()
        self._conn.commit()
        return row is not None

    @staticmethod
    def _row_to_payment(row: Any) -> Payment:
        return Payment(
            id=int(row[0]),
            markaz_id=int(row[1]),
            student_id=int(row[2]),
            amount=Decimal(str(row[3])),
            currency=row[4],
            paid_at=row[5],
            status=PaymentStatus(row[6]),
            note=row[7],
            created_at=row[8],
            updated_at=row[9],
        )
