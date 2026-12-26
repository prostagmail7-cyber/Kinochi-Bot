"""Janrlar bilan ishlash."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Genre


async def list_genres(session: AsyncSession) -> list[Genre]:
    return list(
        (await session.execute(select(Genre).order_by(Genre.id))).scalars().all()
    )


async def get_genre(session: AsyncSession, genre_id: int) -> Genre | None:
    return await session.get(Genre, genre_id)


async def get_by_slug(session: AsyncSession, slug: str) -> Genre | None:
    return (
        await session.execute(select(Genre).where(Genre.slug == slug))
    ).scalar_one_or_none()


async def get_or_create_genre(
    session: AsyncSession, slug: str, name_uz: str, name_ru: str
) -> Genre:
    genre = await get_by_slug(session, slug)
    if genre is not None:
        return genre
    genre = Genre(slug=slug, name_uz=name_uz, name_ru=name_ru)
    session.add(genre)
    await session.flush()
    return genre
