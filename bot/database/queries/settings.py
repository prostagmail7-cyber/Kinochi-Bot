"""Key/value settings queries."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Setting


async def get_value(session: AsyncSession, key: str, default: str = "") -> str:
    setting = await session.get(Setting, key)
    return setting.value if setting is not None else default


async def set_value(session: AsyncSession, key: str, value: str) -> None:
    setting = await session.get(Setting, key)
    if setting is None:
        session.add(Setting(key=key, value=value))
    else:
        setting.value = value
    await session.flush()


async def get_bool(session: AsyncSession, key: str, default: bool = False) -> bool:
    value = await get_value(session, key, "1" if default else "0")
    return value.strip().lower() in {"1", "true", "yes", "on"}


async def get_int(session: AsyncSession, key: str, default: int = 0) -> int:
    value = await get_value(session, key, str(default))
    try:
        return int(value)
    except ValueError:
        return default
