"""Adminlar va huquqlar bilan ishlash."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Admin, AdminRole, User


async def get_by_user_id(session: AsyncSession, user_id: int) -> Admin | None:
    return (
        await session.execute(select(Admin).where(Admin.user_id == user_id))
    ).scalar_one_or_none()


async def get_by_tg_id(session: AsyncSession, tg_id: int) -> Admin | None:
    return (
        await session.execute(
            select(Admin).join(User).where(User.tg_id == tg_id)
        )
    ).scalar_one_or_none()


async def is_admin(session: AsyncSession, user_id: int) -> bool:
    return await get_by_user_id(session, user_id) is not None


async def add_admin(
    session: AsyncSession,
    *,
    user_id: int,
    role: AdminRole = AdminRole.ADMIN,
    permissions: dict | None = None,
    added_by: int | None = None,
) -> Admin | None:
    """Admin qo'shadi. Agar allaqachon mavjud bo'lsa None qaytaradi."""
    if await is_admin(session, user_id):
        return None
    admin = Admin(
        user_id=user_id,
        role=role,
        permissions=permissions or {},
        added_by=added_by,
    )
    session.add(admin)
    await session.flush()
    return admin


async def update_admin(
    session: AsyncSession,
    admin: Admin,
    *,
    role: AdminRole | None = None,
    permissions: dict | None = None,
) -> Admin:
    if role is not None:
        admin.role = role
    if permissions is not None:
        admin.permissions = permissions
    await session.flush()
    return admin


async def remove_admin(session: AsyncSession, admin: Admin) -> None:
    await session.delete(admin)
    await session.flush()


async def remove_by_user_id(session: AsyncSession, user_id: int) -> bool:
    admin = await get_by_user_id(session, user_id)
    if admin is None:
        return False
    await remove_admin(session, admin)
    return True


async def list_admins(session: AsyncSession) -> list[Admin]:
    return list(
        (await session.execute(select(Admin).order_by(Admin.id))).scalars().all()
    )


async def has_permission(
    session: AsyncSession, user_id: int, permission: str
) -> bool:
    admin = await get_by_user_id(session, user_id)
    if admin is None:
        return False
    return admin.has_permission(permission)
