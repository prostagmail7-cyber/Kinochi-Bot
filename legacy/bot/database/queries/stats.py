"""Statistika uchun yig'ma so'rovlar."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import (
    Channel,
    ChannelType,
    Episode,
    Movie,
    Payment,
    PaymentStatus,
    PromoCode,
    User,
    ViewLog,
)
from bot.database.queries.users import utcnow


async def get_overview(session: AsyncSession) -> dict[str, int]:
    """Umumiy ko'rsatkichlar."""
    users = (await session.execute(select(func.count(User.id)))).scalar_one()
    premium = (
        await session.execute(
            select(func.count(User.id)).where(User.is_premium.is_(True))
        )
    ).scalar_one()
    movies = (await session.execute(select(func.count(Movie.id)))).scalar_one()
    views = (
        await session.execute(
            select(func.coalesce(func.sum(Movie.views), 0))
        )
    ).scalar_one()
    revenue = (
        await session.execute(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.status == PaymentStatus.PAID
            )
        )
    ).scalar_one()

    now = utcnow()
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_users = (
        await session.execute(
            select(func.count(User.id)).where(User.created_at >= start_of_day)
        )
    ).scalar_one()

    return {
        "users": users,
        "premium": premium,
        "movies": movies,
        "views": views,
        "revenue": revenue,
        "today_users": today_users,
    }


async def daily_new_users(session: AsyncSession, days: int = 7) -> list[tuple[str, int]]:
    """Oxirgi N kun bo'yicha yangi foydalanuvchilar."""
    since = utcnow() - timedelta(days=days)
    stmt = (
        select(func.date(User.created_at).label("day"), func.count(User.id))
        .where(User.created_at >= since)
        .group_by("day")
        .order_by("day")
    )
    rows = (await session.execute(stmt)).all()
    return [(str(day), int(count)) for day, count in rows]


async def top_movies(
    session: AsyncSession, limit: int = 10
) -> list[tuple[str, int]]:
    stmt = (
        select(Movie.title, Movie.views)
        .where(Movie.is_active.is_(True))
        .order_by(Movie.views.desc())
        .limit(limit)
    )
    return [
        (title, int(views)) for title, views in (await session.execute(stmt)).all()
    ]


async def daily_views(session: AsyncSession, days: int = 7) -> list[tuple[str, int]]:
    since = utcnow() - timedelta(days=days)
    stmt = (
        select(func.date(ViewLog.created_at).label("day"), func.count(ViewLog.id))
        .where(ViewLog.created_at >= since)
        .group_by("day")
        .order_by("day")
    )
    rows = (await session.execute(stmt)).all()
    return [(str(day), int(count)) for day, count in rows]


async def get_owner_extra(session: AsyncSession) -> dict[str, int]:
    """Owner statistikasi uchun qo'shimcha ko'rsatkichlar."""
    payments = (
        await session.execute(
            select(func.count(Payment.id)).where(
                Payment.status == PaymentStatus.PAID
            )
        )
    ).scalar_one()
    episodes = (
        await session.execute(select(func.count(Episode.id)))
    ).scalar_one()
    force = (
        await session.execute(
            select(func.count(Channel.id)).where(
                Channel.type == ChannelType.FORCE,
                Channel.is_active.is_(True),
            )
        )
    ).scalar_one()
    post = (
        await session.execute(
            select(func.count(Channel.id)).where(
                Channel.type == ChannelType.POST,
                Channel.is_active.is_(True),
            )
        )
    ).scalar_one()
    promos = (
        await session.execute(
            select(func.count(PromoCode.id)).where(
                PromoCode.is_active.is_(True)
            )
        )
    ).scalar_one()
    return {
        "payments": int(payments),
        "episodes": int(episodes),
        "force_channels": int(force),
        "post_channels": int(post),
        "active_promos": int(promos),
    }
