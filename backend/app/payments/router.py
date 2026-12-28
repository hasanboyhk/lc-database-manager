from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from ..auth.models import CrossTenantAccessError, ForbiddenError, SessionData
from ..auth.router import get_current_session
from ..tenants.models import Tenant
from ..tenants.router import get_current_tenant
from .models import Payment, PaymentNotFoundError, PaymentStatus, PaymentValidationError
from .service import PaymentService

router = APIRouter(prefix="/payments", tags=["payments"])


class CreatePaymentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    student_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="UZS", min_length=3, max_length=3)
    paid_at: datetime | None = None
    status: PaymentStatus = PaymentStatus.PAID
    note: str | None = Field(default=None, max_length=500)


class UpdatePaymentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    amount: Decimal | None = Field(default=None, gt=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    paid_at: datetime | None = None
    status: PaymentStatus | None = None
    note: str | None = Field(default=None, max_length=500)


class PaymentResponse(BaseModel):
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


def _to_response(payment: Payment) -> PaymentResponse:
    return PaymentResponse(
        id=payment.id,
        markaz_id=payment.markaz_id,
        student_id=payment.student_id,
        amount=payment.amount,
        currency=payment.currency,
        paid_at=payment.paid_at,
        status=payment.status,
        note=payment.note,
        created_at=payment.created_at,
        updated_at=payment.updated_at,
    )


def get_payment_service() -> PaymentService:
    """Dependency placeholder wired by backend/app/main.py."""
    raise RuntimeError("PaymentService dependency sozlanmagan.")


@router.post("", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
def create_payment(
    payload: CreatePaymentRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentResponse:
    try:
        payment = service.create_payment(
            session=session,
            current_markaz_id=tenant.id,
            student_id=payload.student_id,
            amount=payload.amount,
            currency=payload.currency,
            paid_at=payload.paid_at,
            status=payload.status,
            note=payload.note,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except PaymentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except PaymentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_response(payment)


@router.get("", response_model=list[PaymentResponse])
def list_payments(
    student_id: int | None = None,
    payment_status: PaymentStatus | None = None,
    include_cancelled: bool = False,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: PaymentService = Depends(get_payment_service),
) -> list[PaymentResponse]:
    try:
        payments = service.list_payments(
            session=session,
            current_markaz_id=tenant.id,
            student_id=student_id,
            status=payment_status,
            include_cancelled=include_cancelled,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    return [_to_response(p) for p in payments]


@router.get("/{payment_id}", response_model=PaymentResponse)
def get_payment(
    payment_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentResponse:
    try:
        payment = service.get_payment(
            session=session,
            current_markaz_id=tenant.id,
            payment_id=payment_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except PaymentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_response(payment)


@router.patch("/{payment_id}", response_model=PaymentResponse)
def update_payment(
    payment_id: int,
    payload: UpdatePaymentRequest,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentResponse:
    try:
        payment = service.update_payment(
            session=session,
            current_markaz_id=tenant.id,
            payment_id=payment_id,
            amount=payload.amount,
            currency=payload.currency,
            paid_at=payload.paid_at,
            status=payload.status,
            note=payload.note,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except PaymentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except PaymentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return _to_response(payment)


@router.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_payment(
    payment_id: int,
    tenant: Tenant = Depends(get_current_tenant),
    session: SessionData = Depends(get_current_session),
    service: PaymentService = Depends(get_payment_service),
) -> None:
    """Soft-cancel a payment (sets status = 'cancelled') within current tenant."""
    try:
        service.cancel_payment(
            session=session,
            current_markaz_id=tenant.id,
            payment_id=payment_id,
        )
    except (CrossTenantAccessError, ForbiddenError) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except PaymentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
