"""Serial qismlari (episodes) bilan ishlash."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Episode, Movie, ViewLog


async def add_episode(
    session: AsyncSession,
    *,
    movie_id: int,
    episode_num: int,
    video_file_id: str,
    season: int = 1,
    title: str | None = None,
    is_premium: bool = False,
) -> Episode:
    episode = Episode(
        movie_id=movie_id,
        season=season,
        episode_num=episode_num,
        video_file_id=video_file_id,
        title=title,
        is_premium=is_premium,
    )
    session.add(episode)
    await session.flush()
    return episode


async def list_episodes(
    session: AsyncSession, movie_id: int, season: int | None = None
) -> list[Episode]:
    stmt = select(Episode).where(Episode.movie_id == movie_id)
    if season is not None:
        stmt = stmt.where(Episode.season == season)
    stmt = stmt.order_by(Episode.season, Episode.episode_num)
    return list((await session.execute(stmt)).scalars().all())


async def get_episode(session: AsyncSession, episode_id: int) -> Episode | None:
    return await session.get(Episode, episode_id)


async def update_episode(
    session: AsyncSession, episode: Episode, **fields: Any
) -> Episode:
    for key, value in fields.items():
        if hasattr(episode, key):
            setattr(episode, key, value)
    await session.flush()
    return episode


async def delete_episode(session: AsyncSession, episode: Episode) -> None:
    await session.delete(episode)
    await session.flush()


async def count_episodes(session: AsyncSession, movie_id: int) -> int:
    return (
        await session.execute(
            select(func.count(Episode.id)).where(Episode.movie_id == movie_id)
        )
    ).scalar_one()


async def list_seasons(session: AsyncSession, movie_id: int) -> list[int]:
    rows = (
        await session.execute(
            select(Episode.season)
            .where(Episode.movie_id == movie_id)
            .distinct()
            .order_by(Episode.season)
        )
    ).scalars().all()
    return list(rows)


async def register_episode_view(
    session: AsyncSession, *, user_id: int, episode: Episode, movie_id: int
) -> None:
    await session.execute(
        update(Episode)
        .where(Episode.id == episode.id)
        .values(views=Episode.views + 1)
    )
    await session.execute(
        update(Movie).where(Movie.id == movie_id).values(views=Movie.views + 1)
    )
    session.add(ViewLog(user_id=user_id, movie_id=movie_id, episode_id=episode.id))
    await session.flush()
