"""Sevimlilar / keyinroq ro'yxatlari."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Movie, SavedMovie, SavedType


async def add(
    session: AsyncSession,
    user_id: int,
    movie_id: int,
    type: SavedType = SavedType.FAVORITE,
) -> SavedMovie | None:
    if await is_saved(session, user_id, movie_id, type):
        return None
    item = SavedMovie(user_id=user_id, movie_id=movie_id, type=type)
    session.add(item)
    await session.flush()
    return item


async def remove(
    session: AsyncSession,
    user_id: int,
    movie_id: int,
    type: SavedType = SavedType.FAVORITE,
) -> bool:
    item = (
        await session.execute(
            select(SavedMovie).where(
                SavedMovie.user_id == user_id,
                SavedMovie.movie_id == movie_id,
                SavedMovie.type == type,
            )
        )
    ).scalar_one_or_none()
    if item is None:
        return False
    await session.delete(item)
    await session.flush()
    return True


async def is_saved(
    session: AsyncSession,
    user_id: int,
    movie_id: int,
    type: SavedType = SavedType.FAVORITE,
) -> bool:
    return (
        await session.execute(
            select(SavedMovie.id).where(
                SavedMovie.user_id == user_id,
                SavedMovie.movie_id == movie_id,
                SavedMovie.type == type,
            )
        )
    ).scalar_one_or_none() is not None


async def toggle(
    session: AsyncSession,
    user_id: int,
    movie_id: int,
    type: SavedType = SavedType.FAVORITE,
) -> bool:
    """True => saqlandi, False => olib tashlandi."""
    if await is_saved(session, user_id, movie_id, type):
        await remove(session, user_id, movie_id, type)
        return False
    await add(session, user_id, movie_id, type)
    return True


async def list_movies(
    session: AsyncSession,
    user_id: int,
    type: SavedType = SavedType.FAVORITE,
    offset: int = 0,
    limit: int = 10,
) -> tuple[list[Movie], int]:
    total = (
        await session.execute(
            select(func.count(SavedMovie.id)).where(
                SavedMovie.user_id == user_id,
                SavedMovie.type == type,
            )
        )
    ).scalar_one()

    stmt = (
        select(Movie)
        .join(SavedMovie, SavedMovie.movie_id == Movie.id)
        .where(
            SavedMovie.user_id == user_id,
            SavedMovie.type == type,
            Movie.is_active.is_(True),
        )
        .order_by(SavedMovie.id.desc())
        .offset(offset)
        .limit(limit)
    )
    items = list((await session.execute(stmt)).scalars().unique().all())
    return items, total


async def count(
    session: AsyncSession, user_id: int, type: SavedType = SavedType.FAVORITE
) -> int:
    return (
        await session.execute(
            select(func.count(SavedMovie.id)).where(
                SavedMovie.user_id == user_id, SavedMovie.type == type
            )
        )
    ).scalar_one()
