"""Promo-kodlar bilan ishlash."""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import PromoCode, PromoRedemption, User
from bot.database.queries.users import as_aware, utcnow


class PromoResult(str, enum.Enum):
    OK = "ok"
    INVALID = "invalid"
    EXPIRED = "expired"
    USED_UP = "used_up"
    ALREADY_USED = "already_used"
    INACTIVE = "inactive"


async def create_promo(
    session: AsyncSession,
    *,
    code: str,
    days: int = 30,
    max_uses: int = 0,
    expires_at: datetime | None = None,
) -> PromoCode:
    promo = PromoCode(
        code=code.strip().upper(),
        days=days,
        max_uses=max_uses,
        expires_at=expires_at,
    )
    session.add(promo)
    await session.flush()
    return promo


async def get_by_code(session: AsyncSession, code: str) -> PromoCode | None:
    return (
        await session.execute(
            select(PromoCode).where(PromoCode.code == code.strip().upper())
        )
    ).scalar_one_or_none()


async def list_promos(session: AsyncSession, limit: int = 50) -> list[PromoCode]:
    stmt = select(PromoCode).order_by(PromoCode.id.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars().all())


async def get_by_id(session: AsyncSession, promo_id: int) -> PromoCode | None:
    return await session.get(PromoCode, promo_id)


async def is_redeemed(
    session: AsyncSession, promo_id: int, user_id: int
) -> bool:
    return (
        await session.execute(
            select(PromoRedemption.id).where(
                PromoRedemption.promo_id == promo_id,
                PromoRedemption.user_id == user_id,
            )
        )
    ).scalar_one_or_none() is not None


async def redeem(
    session: AsyncSession, user: User, code: str
) -> tuple[PromoResult, PromoCode | None]:
    """Promo-kodni tekshiradi va qo'llaydi (premium berish chaqiruvchida)."""
    promo = await get_by_code(session, code)
    if promo is None:
        return PromoResult.INVALID, None

    if not promo.is_active:
        return PromoResult.INACTIVE, promo

    now = utcnow()
    if promo.expires_at is not None and as_aware(promo.expires_at) < now:
        return PromoResult.EXPIRED, promo

    if promo.max_uses and promo.uses >= promo.max_uses:
        return PromoResult.USED_UP, promo

    if await is_redeemed(session, promo.id, user.id):
        return PromoResult.ALREADY_USED, promo

    promo.uses += 1
    session.add(PromoRedemption(promo_id=promo.id, user_id=user.id))
    await session.flush()
    return PromoResult.OK, promo


async def deactivate(session: AsyncSession, promo: PromoCode) -> PromoCode:
    promo.is_active = False
    await session.flush()
    return promo
