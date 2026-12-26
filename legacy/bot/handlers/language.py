"""Til tanlash handleri."""

from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Language, User
from bot.database.queries import users as users_q
from bot.handlers.common import send_welcome
from bot.i18n import t
from bot.keyboards.callbacks import LangCB

router = Router(name="language")


@router.callback_query(LangCB.filter())
async def choose_language(
    callback: CallbackQuery,
    callback_data: LangCB,
    session: AsyncSession,
    user: User,
    bot_username: str = "",
) -> None:
    try:
        language = Language(callback_data.code)
    except ValueError:
        await callback.answer()
        return

    await users_q.update_language(session, user, language)
    await callback.answer(t(language, "start.language_set"))

    if callback.message is not None:
        try:
            await callback.message.edit_text(t(language, "start.language_set"))
        except Exception:
            pass

    await send_welcome(callback, session, user, language, bot_username)
