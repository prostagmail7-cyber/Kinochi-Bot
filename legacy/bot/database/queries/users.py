"""Foydalanuvchilar bilan ishlash."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Language, User


def as_aware(value: datetime | None) -> datetime | None:
    """Naive datetime ni UTC aware ga aylantiradi (SQLite uchun)."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def get_by_tg_id(session: AsyncSession, tg_id: int) -> User | None:
    return (
        await session.execute(select(User).where(User.tg_id == tg_id))
    ).scalar_one_or_none()


async def get_by_id(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)


async def get_or_create(
    session: AsyncSession,
    tg_id: int,
    full_name: str = "",
    username: str | None = None,
    language: Language | str | None = None,
) -> User:
    """Foydalanuvchini topadi yoki yaratadi."""
    user = await get_by_tg_id(session, tg_id)
    if user is not None:
        # Profil ma'lumotlarini yangilab turamiz
        if full_name and user.full_name != full_name:
            user.full_name = full_name
        if user.username != username:
            user.username = username
        user.last_active = utcnow()
        return user

    lang = language if isinstance(language, Language) else Language.UZ
    if isinstance(language, str):
        try:
            lang = Language(language)
        except ValueError:
            lang = Language.UZ

    user = User(
        tg_id=tg_id,
        full_name=full_name,
        username=username,
        language=lang,
        last_active=utcnow(),
    )
    session.add(user)
    await session.flush()
    return user


async def update_language(
    session: AsyncSession, user: User, language: Language, *, mark_selected: bool = True
) -> User:
    user.language = language
    if mark_selected:
        user.language_selected = True
    await session.flush()
    return user


async def set_blocked(session: AsyncSession, user_id: int, blocked: bool = True) -> None:
    user = await session.get(User, user_id)
    if user is not None:
        user.is_blocked = blocked


async def set_blocked_by_tg_id(
    session: AsyncSession, tg_id: int, blocked: bool = True
) -> None:
    user = await get_by_tg_id(session, tg_id)
    if user is not None:
        user.is_blocked = blocked


async def count_active_users(session: AsyncSession) -> int:
    """Broadcast uchun bloklamagan foydalanuvchilar soni."""
    return (
        await session.execute(
            select(func.count(User.id)).where(User.is_blocked.is_(False))
        )
    ).scalar_one()


def is_premium_active(user: User, now: datetime | None = None) -> bool:
    """Foydalanuvchida faol premium bormi."""
    if not user.is_premium or user.premium_until is None:
        return False
    now = now or utcnow()
    return as_aware(user.premium_until) > now  # type: ignore[operator]


async def grant_premium(
    session: AsyncSession, user: User, days: int, now: datetime | None = None
) -> datetime:
    """Premium qo'shadi (mavjud muddatga qo'shib)."""
    now = now or utcnow()
    current = as_aware(user.premium_until)
    base = current if current and current > now else now
    user.premium_until = base + timedelta(days=days)
    user.is_premium = True
    await session.flush()
    return as_aware(user.premium_until)  # type: ignore[return-value]


async def revoke_premium(session: AsyncSession, user: User) -> None:
    user.is_premium = False
    user.premium_until = None
    await session.flush()


async def refresh_premium_status(session: AsyncSession, user: User) -> bool:
    """Muddati o'tgan premiumni o'chirib, faol holatni qaytaradi."""
    if user.is_premium and not is_premium_active(user):
        user.is_premium = False
        await session.flush()
    return is_premium_active(user)


async def count_users(session: AsyncSession) -> int:
    return (
        await session.execute(select(func.count(User.id)))
    ).scalar_one()


async def count_premium(session: AsyncSession) -> int:
    return (
        await session.execute(
            select(func.count(User.id)).where(User.is_premium.is_(True))
        )
    ).scalar_one()


async def count_new_today(session: AsyncSession) -> int:
    now = utcnow()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        await session.execute(
            select(func.count(User.id)).where(User.created_at >= start)
        )
    ).scalar_one()


async def iter_user_ids(
    session: AsyncSession, batch_size: int = 1000, include_blocked: bool = False
) -> AsyncIterator[int]:
    """Broadcast uchun barcha tg_id larni oqim bilan qaytaradi."""
    last_id = 0
    while True:
        stmt = select(User.id, User.tg_id).where(User.id > last_id)
        if not include_blocked:
            stmt = stmt.where(User.is_blocked.is_(False))
        stmt = stmt.order_by(User.id).limit(batch_size)

        rows = (await session.execute(stmt)).all()
        if not rows:
            break
        for _, tg_id in rows:
            yield tg_id
        last_id = rows[-1][0]
