"""Sponsor/subscription and post-channel queries."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.base import utcnow
from bot.database.models import BotVerification, PostChannel, SponsorChannel, SponsorKind


async def list_active(session: AsyncSession) -> list[SponsorChannel]:
    rows = await session.scalars(
        select(SponsorChannel)
        .where(SponsorChannel.is_active.is_(True))
        .order_by(SponsorChannel.sort_order, SponsorChannel.id)
    )
    return list(rows.all())


async def list_all(session: AsyncSession) -> list[SponsorChannel]:
    rows = await session.scalars(
        select(SponsorChannel).order_by(SponsorChannel.sort_order, SponsorChannel.id)
    )
    return list(rows.all())


async def get(session: AsyncSession, sponsor_id: int) -> SponsorChannel | None:
    return await session.get(SponsorChannel, sponsor_id)


async def get_by_chat_id(session: AsyncSession, chat_id: int) -> SponsorChannel | None:
    return await session.scalar(
        select(SponsorChannel).where(SponsorChannel.chat_id == chat_id)
    )


async def add(
    session: AsyncSession,
    *,
    chat_id: int,
    title: str,
    kind: SponsorKind,
    username: str | None,
    invite_link: str | None,
    min_members: int,
    expires_at,
    verification_secret: str | None,
    added_by: int,
    current_members: int = 0,
) -> SponsorChannel:
    sponsor = SponsorChannel(
        chat_id=chat_id,
        title=title[:255],
        kind=kind,
        username=username,
        invite_link=invite_link,
        min_members=max(0, min_members),
        expires_at=expires_at,
        verification_secret=verification_secret,
        added_by=added_by,
        is_active=True,
        current_members=max(0, current_members),
    )
    session.add(sponsor)
    await session.flush()
    return sponsor


async def toggle(session: AsyncSession, sponsor: SponsorChannel) -> bool:
    sponsor.is_active = not sponsor.is_active
    await session.flush()
    return sponsor.is_active


async def delete(session: AsyncSession, sponsor: SponsorChannel) -> None:
    await session.delete(sponsor)


async def list_post_channels(session: AsyncSession, active_only: bool = True) -> list[PostChannel]:
    stmt = select(PostChannel).order_by(PostChannel.id)
    if active_only:
        stmt = stmt.where(PostChannel.is_active.is_(True))
    rows = await session.scalars(stmt)
    return list(rows.all())


async def get_post_by_chat_id(session: AsyncSession, chat_id: int) -> PostChannel | None:
    return await session.scalar(select(PostChannel).where(PostChannel.chat_id == chat_id))


async def add_post_channel(
    session: AsyncSession,
    *,
    chat_id: int,
    title: str,
    username: str | None,
    added_by: int,
) -> PostChannel:
    channel = PostChannel(chat_id=chat_id, title=title[:255], username=username, added_by=added_by)
    session.add(channel)
    await session.flush()
    return channel


async def toggle_post_channel(session: AsyncSession, channel: PostChannel) -> bool:
    channel.is_active = not channel.is_active
    await session.flush()
    return channel.is_active


async def delete_post_channel(session: AsyncSession, channel: PostChannel) -> None:
    await session.delete(channel)


async def verify_bot_subscription(
    session: AsyncSession, sponsor_id: int, user_id: int, hours: int = 24
) -> BotVerification:
    verification = await session.scalar(
        select(BotVerification).where(
            BotVerification.sponsor_id == sponsor_id, BotVerification.user_id == user_id
        )
    )
    until = utcnow() + timedelta(hours=max(1, min(hours, 168)))
    if verification is None:
        verification = BotVerification(
            sponsor_id=sponsor_id, user_id=user_id, expires_at=until
        )
        session.add(verification)
    else:
        verification.expires_at = until
    await session.flush()
    return verification


async def is_bot_subscription_valid(
    session: AsyncSession, sponsor_id: int, user_id: int
) -> bool:
    verification = await session.scalar(
        select(BotVerification).where(
            BotVerification.sponsor_id == sponsor_id,
            BotVerification.user_id == user_id,
            BotVerification.expires_at > utcnow(),
        )
    )
    return verification is not None


async def cleanup_bot_verifications(session: AsyncSession) -> int:
    result = await session.execute(
        sa_delete(BotVerification).where(BotVerification.expires_at < utcnow())
    )
    return int(result.rowcount or 0)
