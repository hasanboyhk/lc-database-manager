from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from enum import Enum

CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
MAX_NOTE_LENGTH = 500


class PaymentStatus(str, Enum):
    PAID = "paid"
    PENDING = "pending"
    CANCELLED = "cancelled"


class PaymentError(Exception):
    """Base error for payment operations."""


class PaymentValidationError(PaymentError):
    """Raised when payment input fails validation."""


class PaymentNotFoundError(PaymentError):
    """Raised when payment or student is not found within current tenant."""


@dataclass(frozen=True)
class Payment:
    id: int
    markaz_id: int
    student_id: int
    amount: Decimal
    currency: str
    paid_at: datetime
    status: PaymentStatus
    note: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


def validate_amount(value: Decimal | int | float | str) -> Decimal:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise PaymentValidationError("To'lov summasi son bo'lishi kerak.") from exc
    if dec <= 0:
        raise PaymentValidationError("To'lov summasi 0 dan katta bo'lishi kerak.")
    if dec > Decimal("9999999999.99"):
        raise PaymentValidationError("To'lov summasi ruxsat etilgan chegaradan oshdi.")
    quantized = dec.quantize(Decimal("0.01"))
    if quantized != dec:
        raise PaymentValidationError(
            "To'lov summasida verguldan keyin ko'pi bilan 2 ta raqam bo'lishi mumkin."
        )
    return quantized


def validate_currency(value: str) -> str:
    if not isinstance(value, str):
        raise PaymentValidationError("Valyuta matn bo'lishi kerak.")
    normalized = value.strip().upper()
    if not CURRENCY_RE.match(normalized):
        raise PaymentValidationError("Valyuta 3 ta lotin harfidan iborat bo'lishi kerak (masalan: UZS).")
    return normalized


def validate_note(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise PaymentValidationError("Izoh matn bo'lishi kerak.")
    cleaned = value.strip()
    if len(cleaned) > MAX_NOTE_LENGTH:
        raise PaymentValidationError(f"Izoh {MAX_NOTE_LENGTH} belgidan oshmasligi kerak.")
    return cleaned or None
