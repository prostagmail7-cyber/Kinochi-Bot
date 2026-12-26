"""Qidiruv tarixi."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import SearchHistory


async def add(session: AsyncSession, user_id: int, query: str) -> None:
    query = query.strip()
    if not query:
        return
    # Takrorlarni oldini olish
    await session.execute(
        delete(SearchHistory).where(
            SearchHistory.user_id == user_id,
            SearchHistory.query == query,
        )
    )
    session.add(SearchHistory(user_id=user_id, query=query))
    await session.flush()


async def recent(
    session: AsyncSession, user_id: int, limit: int = 5
) -> list[str]:
    stmt = (
        select(SearchHistory.query)
        .where(SearchHistory.user_id == user_id)
        .order_by(SearchHistory.id.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def recent_items(
    session: AsyncSession, user_id: int, limit: int = 5
) -> list[SearchHistory]:
    stmt = (
        select(SearchHistory)
        .where(SearchHistory.user_id == user_id)
        .order_by(SearchHistory.id.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_for_user(
    session: AsyncSession, user_id: int, item_id: int
) -> SearchHistory | None:
    return (
        await session.execute(
            select(SearchHistory).where(
                SearchHistory.id == item_id,
                SearchHistory.user_id == user_id,
            )
        )
    ).scalar_one_or_none()


async def clear(session: AsyncSession, user_id: int) -> None:
    await session.execute(
        delete(SearchHistory).where(SearchHistory.user_id == user_id)
    )
    await session.flush()
