"""Episode queries for series and season pagination."""

from __future__ import annotations

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bot.database.models import Episode, Movie


async def get(session: AsyncSession, episode_id: int) -> Episode | None:
    return await session.scalar(
        select(Episode)
        .where(Episode.id == episode_id)
        .options(selectinload(Episode.movie))
    )


async def list_season(
    session: AsyncSession,
    movie_id: int,
    season: int,
    page: int = 0,
    per_page: int = 8,
) -> tuple[list[Episode], int]:
    filters = [Episode.movie_id == movie_id, Episode.season == season]
    total = int(
        (await session.scalar(select(func.count(Episode.id)).where(*filters))) or 0
    )
    rows = await session.scalars(
        select(Episode)
        .where(*filters)
        .order_by(Episode.episode_number)
        .offset(page * per_page)
        .limit(per_page)
    )
    return list(rows.all()), total


async def list_all_season(session: AsyncSession, movie_id: int, season: int) -> list[Episode]:
    rows = await session.scalars(
        select(Episode)
        .where(Episode.movie_id == movie_id, Episode.season == season)
        .order_by(Episode.episode_number)
    )
    return list(rows.all())


async def seasons(session: AsyncSession, movie_id: int) -> list[int]:
    rows = await session.scalars(
        select(Episode.season)
        .where(Episode.movie_id == movie_id)
        .distinct()
        .order_by(Episode.season)
    )
    return [int(season) for season in rows.all()]


async def max_number(session: AsyncSession, movie_id: int, season: int) -> int:
    value = await session.scalar(
        select(func.max(Episode.episode_number)).where(
            Episode.movie_id == movie_id, Episode.season == season
        )
    )
    return int(value or 0)


async def last_season(session: AsyncSession, movie_id: int) -> int:
    value = await session.scalar(
        select(func.max(Episode.season)).where(Episode.movie_id == movie_id)
    )
    return int(value or 1)


async def next_episode(session: AsyncSession, episode: Episode) -> Episode | None:
    return await session.scalar(
        select(Episode)
        .where(
            Episode.movie_id == episode.movie_id,
            or_(
                Episode.season > episode.season,
                and_(
                    Episode.season == episode.season,
                    Episode.episode_number > episode.episode_number,
                ),
            ),
        )
        .order_by(Episode.season, Episode.episode_number)
        .limit(1)
        .options(selectinload(Episode.movie))
    )


async def first_episode(
    session: AsyncSession, movie_id: int, season: int | None = None
) -> Episode | None:
    stmt = select(Episode).where(Episode.movie_id == movie_id)
    if season is not None:
        stmt = stmt.where(Episode.season == season)
    return await session.scalar(
        stmt.order_by(Episode.season, Episode.episode_number)
        .limit(1)
        .options(selectinload(Episode.movie))
    )


async def create(session: AsyncSession, **values) -> Episode:
    episode = Episode(**values)
    session.add(episode)
    await session.flush()
    return episode


async def delete(session: AsyncSession, episode: Episode) -> None:
    await session.delete(episode)


async def count_all(session: AsyncSession) -> int:
    return int((await session.scalar(select(func.count(Episode.id)))) or 0)


async def increment_views(session: AsyncSession, episode_id: int) -> None:
    await session.execute(
        update(Episode).where(Episode.id == episode_id).values(views=Episode.views + 1)
    )


async def list_for_movie(session: AsyncSession, movie_id: int) -> list[Episode]:
    rows = await session.scalars(
        select(Episode)
        .where(Episode.movie_id == movie_id)
        .order_by(Episode.season, Episode.episode_number)
    )
    return list(rows.all())


async def movie_exists(session: AsyncSession, movie_id: int) -> bool:
    return await session.scalar(select(Movie.id).where(Movie.id == movie_id)) is not None
