"""Kanallar (majburiy obuna + post) bilan ishlash."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Channel, ChannelType


async def add_channel(
    session: AsyncSession,
    *,
    chat_id: int,
    title: str = "",
    invite_link: str | None = None,
    type: ChannelType = ChannelType.FORCE,
    sort_order: int = 0,
) -> Channel:
    channel = Channel(
        chat_id=chat_id,
        title=title,
        invite_link=invite_link,
        type=type,
        sort_order=sort_order,
    )
    session.add(channel)
    await session.flush()
    return channel


async def get_by_chat_id(session: AsyncSession, chat_id: int) -> Channel | None:
    return (
        await session.execute(select(Channel).where(Channel.chat_id == chat_id))
    ).scalar_one_or_none()


async def get_by_id(session: AsyncSession, channel_id: int) -> Channel | None:
    return await session.get(Channel, channel_id)


async def list_channels(
    session: AsyncSession,
    *,
    type: ChannelType | None = None,
    active_only: bool = True,
) -> list[Channel]:
    stmt = select(Channel)
    if type is not None:
        stmt = stmt.where(Channel.type == type)
    if active_only:
        stmt = stmt.where(Channel.is_active.is_(True))
    stmt = stmt.order_by(Channel.sort_order, Channel.id)
    return list((await session.execute(stmt)).scalars().all())


async def list_force(session: AsyncSession, active_only: bool = True) -> list[Channel]:
    return await list_channels(session, type=ChannelType.FORCE, active_only=active_only)


async def list_post(session: AsyncSession, active_only: bool = True) -> list[Channel]:
    return await list_channels(session, type=ChannelType.POST, active_only=active_only)


async def remove_channel(session: AsyncSession, channel: Channel) -> None:
    await session.delete(channel)
    await session.flush()


async def set_active(
    session: AsyncSession, channel: Channel, active: bool
) -> Channel:
    channel.is_active = active
    await session.flush()
    return channel


async def count_channels(session: AsyncSession, type: ChannelType | None = None) -> int:
    stmt = select(func.count(Channel.id))
    if type is not None:
        stmt = stmt.where(Channel.type == type)
    return (await session.execute(stmt)).scalar_one()
