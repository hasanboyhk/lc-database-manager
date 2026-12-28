from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from ..auth.models import CrossTenantAccessError, ForbiddenError, Role, SessionData
from .models import (
    Payment,
    PaymentNotFoundError,
    PaymentStatus,
    validate_amount,
    validate_currency,
    validate_note,
)
from .repository import PaymentRepository

READ_ROLES = frozenset({Role.SUPERADMIN, Role.MARKAZ_ADMIN, Role.OQITUVCHI})
WRITE_ROLES = frozenset({Role.SUPERADMIN, Role.MARKAZ_ADMIN})


class PaymentService:
    def __init__(self, repo: PaymentRepository) -> None:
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

    def create_payment(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        student_id: int,
        amount: Decimal | int | float | str,
        currency: str = "UZS",
        paid_at: datetime | None = None,
        status: PaymentStatus = PaymentStatus.PAID,
        note: str | None = None,
    ) -> Payment:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        clean_amount = validate_amount(amount)
        clean_currency = validate_currency(currency)
        clean_note = validate_note(note)
        resolved_paid_at = paid_at if paid_at is not None else datetime.now(timezone.utc)

        if not self._repo.student_exists(
            markaz_id=current_markaz_id,
            student_id=student_id,
        ):
            raise PaymentNotFoundError("O'quvchi topilmadi.")

        return self._repo.create(
            markaz_id=current_markaz_id,
            student_id=student_id,
            amount=clean_amount,
            currency=clean_currency,
            paid_at=resolved_paid_at,
            status=status,
            note=clean_note,
        )

    def list_payments(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        student_id: int | None = None,
        status: PaymentStatus | None = None,
        include_cancelled: bool = False,
    ) -> list[Payment]:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, READ_ROLES)

        return self._repo.list_payments(
            markaz_id=current_markaz_id,
            student_id=student_id,
            status=status,
            include_cancelled=include_cancelled,
        )

    def get_payment(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        payment_id: int,
    ) -> Payment:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, READ_ROLES)

        payment = self._repo.get_by_id(
            markaz_id=current_markaz_id,
            payment_id=payment_id,
        )
        if payment is None:
            raise PaymentNotFoundError("To'lov topilmadi.")
        return payment

    def update_payment(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        payment_id: int,
        amount: Decimal | int | float | str | None = None,
        currency: str | None = None,
        paid_at: datetime | None = None,
        status: PaymentStatus | None = None,
        note: str | None = None,
    ) -> Payment:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        clean_amount = validate_amount(amount) if amount is not None else None
        clean_currency = validate_currency(currency) if currency is not None else None
        clean_note = validate_note(note) if note is not None else None

        updated = self._repo.update(
            markaz_id=current_markaz_id,
            payment_id=payment_id,
            amount=clean_amount,
            currency=clean_currency,
            paid_at=paid_at,
            status=status,
            note=clean_note,
        )
        if updated is None:
            raise PaymentNotFoundError("To'lov topilmadi.")
        return updated

    def cancel_payment(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        payment_id: int,
    ) -> None:
        self._assert_same_tenant(session, current_markaz_id)
        self._require_role(session, WRITE_ROLES)

        cancelled = self._repo.cancel(
            markaz_id=current_markaz_id,
            payment_id=payment_id,
        )
        if not cancelled:
            raise PaymentNotFoundError("To'lov topilmadi.")
