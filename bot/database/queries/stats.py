"""Aggregated analytics for the owner and admin dashboards."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.base import utcnow
from bot.database.models import (
    BroadcastLog,
    Episode,
    Movie,
    MovieKind,
    PostChannel,
    SavedMovie,
    SponsorChannel,
    User,
    WatchHistory,
)


async def summary(session: AsyncSession) -> dict:
    now = utcnow()
    start_of_day = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
    week_ago = now - timedelta(days=7)

    users = int((await session.scalar(select(func.count(User.id)))) or 0)
    premium = int(
        (
            await session.scalar(
                select(func.count(User.id)).where(
                    User.is_premium.is_(True),
                    (User.premium_until.is_(None)) | (User.premium_until > now),
                )
            )
        )
        or 0
    )
    blocked = int(
        (await session.scalar(select(func.count(User.id)).where(User.is_blocked.is_(True)))) or 0
    )
    new_today = int(
        (
            await session.scalar(
                select(func.count(User.id)).where(User.created_at >= start_of_day)
            )
        )
        or 0
    )
    new_week = int(
        (
            await session.scalar(
                select(func.count(User.id)).where(User.created_at >= week_ago)
            )
        )
        or 0
    )

    movies = int(
        (
            await session.scalar(
                select(func.count(Movie.id)).where(Movie.kind == MovieKind.MOVIE)
            )
        )
        or 0
    )
    series = int(
        (
            await session.scalar(
                select(func.count(Movie.id)).where(Movie.kind == MovieKind.SERIES)
            )
        )
        or 0
    )
    episodes = int((await session.scalar(select(func.count(Episode.id)))) or 0)
    views = int((await session.scalar(select(func.coalesce(func.sum(Movie.views), 0)))) or 0)
    episode_views = int(
        (await session.scalar(select(func.coalesce(func.sum(Episode.views), 0)))) or 0
    )
    saved = int((await session.scalar(select(func.count(SavedMovie.id)))) or 0)
    watched = int((await session.scalar(select(func.count(WatchHistory.id)))) or 0)
    sponsors = int(
        (
            await session.scalar(
                select(func.count(SponsorChannel.id)).where(
                    SponsorChannel.is_active.is_(True)
                )
            )
        )
        or 0
    )
    post_channels = int(
        (
            await session.scalar(
                select(func.count(PostChannel.id)).where(PostChannel.is_active.is_(True))
            )
        )
        or 0
    )
    broadcasts = int((await session.scalar(select(func.count(BroadcastLog.id)))) or 0)

    top_rows = await session.execute(
        select(Movie.id, Movie.title, Movie.views)
        .where(Movie.is_active.is_(True))
        .order_by(Movie.views.desc(), Movie.rating.desc())
        .limit(5)
    )

    return {
        "users": users,
        "premium": premium,
        "blocked": blocked,
        "new_today": new_today,
        "new_week": new_week,
        "movies": movies,
        "series": series,
        "episodes": episodes,
        "views": views,
        "episode_views": episode_views,
        "saved": saved,
        "watched": watched,
        "sponsors": sponsors,
        "post_channels": post_channels,
        "broadcasts": broadcasts,
        "top": [tuple(row) for row in top_rows.all()],
    }
