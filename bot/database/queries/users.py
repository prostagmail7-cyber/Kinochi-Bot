"""User persistence and audience helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.base import utcnow
from bot.database.models import User


async def get(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)


async def get_or_create(
    session: AsyncSession,
    user_id: int,
    full_name: str = "",
    username: str | None = None,
) -> User:
    user = await session.get(User, user_id)
    if user is None:
        user = User(
            id=user_id,
            full_name=full_name[:255],
            username=username,
            ui_mode=settings.default_ui,
            last_seen=utcnow(),
        )
        session.add(user)
    else:
        user.full_name = full_name[:255] or user.full_name
        user.username = username
        user.last_seen = utcnow()
        user.is_blocked = False
    await session.flush()
    return user


async def set_ui_mode(session: AsyncSession, user: User, mode: str) -> None:
    user.ui_mode = "reply" if mode == "reply" else "inline"
    await session.flush()


async def grant_premium(session: AsyncSession, user: User, days: int) -> datetime:
    now = utcnow()
    current = user.premium_until
    if current is not None and current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    base = current if current is not None and current > now else now
    until = base + timedelta(days=max(days, 1))
    user.is_premium = True
    user.premium_until = until
    await session.flush()
    return until


async def revoke_premium(session: AsyncSession, user: User) -> None:
    user.is_premium = False
    user.premium_until = None
    await session.flush()


async def expire_old_premiums(session: AsyncSession) -> int:
    now = utcnow()
    result = await session.execute(
        update(User)
        .where(User.is_premium.is_(True), User.premium_until.is_not(None), User.premium_until < now)
        .values(is_premium=False)
    )
    return int(result.rowcount or 0)


async def mark_blocked(session: AsyncSession, user_id: int) -> None:
    await session.execute(update(User).where(User.id == user_id).values(is_blocked=True))


async def all_recipient_ids(session: AsyncSession, include_blocked: bool = False) -> list[int]:
    stmt = select(User.id).order_by(User.id)
    if not include_blocked:
        stmt = stmt.where(User.is_blocked.is_(False))
    return list((await session.scalars(stmt)).all())


async def count_recipients(session: AsyncSession) -> int:
    from sqlalchemy import func

    return int(
        (
            await session.scalar(
                select(func.count(User.id)).where(User.is_blocked.is_(False))
            )
        )
        or 0
    )
