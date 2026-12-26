"""Key-value sozlamalar bilan ishlash."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Setting


async def get_setting(
    session: AsyncSession, key: str, default: str | None = None
) -> str | None:
    setting = await session.get(Setting, key)
    return setting.value if setting is not None else default


async def set_setting(session: AsyncSession, key: str, value: str) -> Setting:
    setting = await session.get(Setting, key)
    if setting is None:
        setting = Setting(key=key, value=value)
        session.add(setting)
    else:
        setting.value = value
    await session.flush()
    return setting


async def get_all(session: AsyncSession) -> dict[str, str]:
    rows = (await session.execute(select(Setting))).scalars().all()
    return {row.key: row.value for row in rows}


async def get_bool(
    session: AsyncSession, key: str, default: bool = False
) -> bool:
    value = await get_setting(session, key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


async def get_int(
    session: AsyncSession, key: str, default: int = 0
) -> int:
    value = await get_setting(session, key)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default
