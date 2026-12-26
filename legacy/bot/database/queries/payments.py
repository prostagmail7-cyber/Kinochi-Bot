"""To'lovlar bilan ishlash."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import (
    Payment,
    PaymentProvider,
    PaymentStatus,
    PaymentType,
)
from bot.database.queries.users import utcnow


async def create_payment(
    session: AsyncSession,
    *,
    user_id: int,
    payment_type: PaymentType,
    provider: PaymentProvider,
    amount: int,
    currency: str = "UZS",
    period_days: int = 0,
    movie_id: int | None = None,
    external_id: str | None = None,
    payload: dict | None = None,
) -> Payment:
    payment = Payment(
        user_id=user_id,
        payment_type=payment_type,
        provider=provider,
        amount=amount,
        currency=currency,
        period_days=period_days,
        movie_id=movie_id,
        external_id=external_id,
        payload=payload or {},
        status=PaymentStatus.PENDING,
    )
    session.add(payment)
    await session.flush()
    return payment


async def get_by_id(session: AsyncSession, payment_id: int) -> Payment | None:
    return await session.get(Payment, payment_id)


async def get_by_external(
    session: AsyncSession, provider: PaymentProvider, external_id: str
) -> Payment | None:
    return (
        await session.execute(
            select(Payment).where(
                Payment.provider == provider,
                Payment.external_id == external_id,
            )
        )
    ).scalar_one_or_none()


async def _set_status(
    session: AsyncSession, payment: Payment, status: PaymentStatus
) -> Payment:
    payment.status = status
    if status == PaymentStatus.PAID:
        payment.paid_at = utcnow()
    await session.flush()
    return payment


async def mark_paid(
    session: AsyncSession, payment: Payment, paid_at: datetime | None = None
) -> Payment:
    payment.status = PaymentStatus.PAID
    payment.paid_at = paid_at or utcnow()
    await session.flush()
    return payment


async def mark_failed(session: AsyncSession, payment: Payment) -> Payment:
    return await _set_status(session, payment, PaymentStatus.FAILED)


async def mark_canceled(session: AsyncSession, payment: Payment) -> Payment:
    return await _set_status(session, payment, PaymentStatus.CANCELED)


async def mark_refunded(session: AsyncSession, payment: Payment) -> Payment:
    return await _set_status(session, payment, PaymentStatus.REFUNDED)


async def list_user_payments(
    session: AsyncSession, user_id: int, limit: int = 20
) -> list[Payment]:
    stmt = (
        select(Payment)
        .where(Payment.user_id == user_id)
        .order_by(Payment.id.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def list_recent(session: AsyncSession, limit: int = 20) -> list[Payment]:
    stmt = select(Payment).order_by(Payment.id.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars().all())


async def total_revenue(session: AsyncSession) -> int:
    return (
        await session.execute(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.status == PaymentStatus.PAID
            )
        )
    ).scalar_one()


async def count_paid(session: AsyncSession) -> int:
    return (
        await session.execute(
            select(func.count(Payment.id)).where(
                Payment.status == PaymentStatus.PAID
            )
        )
    ).scalar_one()


async def has_purchased_movie(
    session: AsyncSession, user_id: int, movie_id: int
) -> bool:
    """Foydalanuvchi shu kinoni alohida sotib olganmi."""
    return (
        await session.execute(
            select(Payment.id)
            .where(
                Payment.user_id == user_id,
                Payment.movie_id == movie_id,
                Payment.payment_type == PaymentType.SINGLE_MOVIE,
                Payment.status == PaymentStatus.PAID,
            )
            .limit(1)
        )
    ).scalar_one_or_none() is not None
