"""Subscription information commands."""

from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import User
from bot.database.queries import sponsors as sponsors_q
from bot.services.subscription import subscription_service

router = Router(name="subscription")


@router.message(Command("channels", "subscription"))
async def required_channels(
    message: Message, session: AsyncSession, user: User
) -> None:
    sponsors = await sponsors_q.list_active(session)
    if not sponsors:
        await message.answer(
            "<b>✅ Majburiy kanallar yo‘q</b>\n\n"
            "Hozircha bu botda majburiy obuna yo‘q."
        )
        return

    missing = await subscription_service.missing_sponsors(
        message.bot, session, user.id, use_cache=False
    )
    if not missing:
        await message.answer(
            "<b>✅ Obuna bajarilgan</b>\n\n"
            "Siz barcha majburiy kanallarga a’zosiz. Marhamat, kino tanlang!"
        )
        return

    await message.answer(
        subscription_service.join_text(missing),
        reply_markup=subscription_service.join_markup(missing),
    )
