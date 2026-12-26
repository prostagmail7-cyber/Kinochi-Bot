"""Watchlist and watch-history persistence."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bot.database.base import utcnow
from bot.database.models import Episode, Movie, SavedMovie, WatchHistory


async def is_saved(session: AsyncSession, user_id: int, movie_id: int) -> bool:
    row = await session.scalar(
        select(SavedMovie.id).where(
            SavedMovie.user_id == user_id, SavedMovie.movie_id == movie_id
        )
    )
    return row is not None


async def toggle_saved(session: AsyncSession, user_id: int, movie_id: int) -> bool:
    saved = await session.scalar(
        select(SavedMovie).where(
            SavedMovie.user_id == user_id, SavedMovie.movie_id == movie_id
        )
    )
    if saved is None:
        session.add(SavedMovie(user_id=user_id, movie_id=movie_id))
        await session.flush()
        return True
    await session.delete(saved)
    await session.flush()
    return False


async def list_saved(
    session: AsyncSession, user_id: int, page: int = 0, per_page: int = 8
) -> tuple[list[SavedMovie], int]:
    total = int(
        (
            await session.scalar(
                select(func.count(SavedMovie.id))
                .join(Movie, Movie.id == SavedMovie.movie_id)
                .where(SavedMovie.user_id == user_id, Movie.is_active.is_(True))
            )
        )
        or 0
    )
    rows = await session.scalars(
        select(SavedMovie)
        .join(Movie, Movie.id == SavedMovie.movie_id)
        .where(SavedMovie.user_id == user_id, Movie.is_active.is_(True))
        .options(selectinload(SavedMovie.movie).selectinload(Movie.genres))
        .order_by(SavedMovie.created_at.desc())
        .offset(page * per_page)
        .limit(per_page)
    )
    return list(rows.all()), total


async def record_watch(
    session: AsyncSession,
    user_id: int,
    movie: Movie,
    episode: Episode | None,
    quality: str,
) -> None:
    history = await session.scalar(
        select(WatchHistory).where(
            WatchHistory.user_id == user_id, WatchHistory.movie_id == movie.id
        )
    )
    if history is None:
        history = WatchHistory(user_id=user_id, movie_id=movie.id)
        session.add(history)
    history.episode_id = episode.id if episode is not None else None
    history.season = episode.season if episode is not None else None
    history.episode_number = episode.episode_number if episode is not None else None
    history.quality = quality
    history.watched_at = utcnow()
    await session.flush()


async def list_history(
    session: AsyncSession, user_id: int, page: int = 0, per_page: int = 8
) -> tuple[list[WatchHistory], int]:
    total = int(
        (
            await session.scalar(
                select(func.count(WatchHistory.id))
                .join(Movie, Movie.id == WatchHistory.movie_id)
                .where(WatchHistory.user_id == user_id, Movie.is_active.is_(True))
            )
        )
        or 0
    )
    rows = await session.scalars(
        select(WatchHistory)
        .join(Movie, Movie.id == WatchHistory.movie_id)
        .where(WatchHistory.user_id == user_id, Movie.is_active.is_(True))
        .options(
            selectinload(WatchHistory.movie).selectinload(Movie.genres),
            selectinload(WatchHistory.episode),
        )
        .order_by(WatchHistory.watched_at.desc())
        .offset(page * per_page)
        .limit(per_page)
    )
    return list(rows.all()), total


async def count_saved(session: AsyncSession) -> int:
    return int((await session.scalar(select(func.count(SavedMovie.id)))) or 0)


async def count_history(session: AsyncSession) -> int:
    return int((await session.scalar(select(func.count(WatchHistory.id)))) or 0)
