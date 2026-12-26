"""Audit loglar (admin harakatlari)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import AuditLog


async def log_action(
    session: AsyncSession,
    *,
    admin_user_id: int | None,
    action: str,
    details: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        admin_user_id=admin_user_id,
        action=action,
        details=details or {},
    )
    session.add(entry)
    await session.flush()
    return entry


async def list_logs(session: AsyncSession, limit: int = 50) -> list[AuditLog]:
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars().all())
