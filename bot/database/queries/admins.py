"""Admin RBAC queries."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Admin


async def is_admin(session: AsyncSession, user_id: int) -> bool:
    row = await session.scalar(
        select(Admin.id).where(Admin.user_id == user_id, Admin.is_active.is_(True))
    )
    return row is not None


async def get(session: AsyncSession, user_id: int) -> Admin | None:
    return await session.scalar(select(Admin).where(Admin.user_id == user_id))


async def list_all(session: AsyncSession) -> list[Admin]:
    return list((await session.scalars(select(Admin).order_by(Admin.created_at))).all())


async def add(session: AsyncSession, user_id: int, added_by: int) -> Admin:
    existing = await get(session, user_id)
    if existing is not None:
        existing.is_active = True
        await session.flush()
        return existing
    admin = Admin(user_id=user_id, added_by=added_by, is_active=True)
    session.add(admin)
    await session.flush()
    return admin


async def remove(session: AsyncSession, user_id: int) -> bool:
    admin = await get(session, user_id)
    if admin is None:
        return False
    await session.delete(admin)
    return True
