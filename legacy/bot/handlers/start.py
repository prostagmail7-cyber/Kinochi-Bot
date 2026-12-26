"""Start, welcome va asosiy komandalar."""

from __future__ import annotations

import logging

from aiogram import Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import SavedType, User
from bot.database.queries import channels as channels_q
from bot.database.queries import movies as movies_q
from bot.database.queries import saved as saved_q
from bot.handlers.common import send_welcome
from bot.i18n import t
from bot.keyboards.callbacks import SubCheckCB
from bot.keyboards.inline import language_kb, movie_card_kb
from bot.utils.formatting import movie_card_text

logger = logging.getLogger(__name__)

router = Router(name="start")

_SUBSCRIBED_STATUSES = {"creator", "administrator", "member"}


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    session: AsyncSession,
    user: User,
    lang,
    state: FSMContext,
    bot_username: str = "",
) -> None:
    await state.clear()
    # Birinchi marta — til tanlash
    if not user.language_selected:
        await message.answer(
            t(lang, "start.choose_language"),
            reply_markup=language_kb(),
        )
        return

    # Deep link: ?start=movie_<id>
    payload = ""
    if message.text and " " in message.text:
        payload = message.text.split(maxsplit=1)[1].strip()

    if payload.startswith("movie_"):
        try:
            movie_id = int(payload.removeprefix("movie_"))
        except ValueError:
            movie_id = 0
        movie = await movies_q.get_by_id(session, movie_id) if movie_id else None
        if movie is not None and movie.is_active:
            is_saved = await saved_q.is_saved(
                session, user.id, movie.id, SavedType.FAVORITE
            )
            await message.answer(
                movie_card_text(movie, lang),
                reply_markup=movie_card_kb(
                    movie,
                    lang,
                    is_saved=is_saved,
                    is_serial=movie.is_serial,
                    back_section="movies",
                ),
            )
            return

    await send_welcome(message, session, user, lang, bot_username)


@router.callback_query(SubCheckCB.filter())
async def check_subscription(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    lang,
    bot_username: str = "",
) -> None:
    """«✅ Tekshirish» tugmasi — majburiy obunani qayta tekshiradi."""
    channels = await channels_q.list_force(session)
    if not channels:
        await callback.answer()
        await send_welcome(callback, session, user, lang, bot_username)
        return

    missing: list[str] = []
    for channel in channels:
        try:
            member = await callback.bot.get_chat_member(
                chat_id=channel.chat_id, user_id=user.tg_id
            )
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            # Bot admin emas yoki kanal topilmadi — foydalanuvchini bloklamaymiz
            logger.warning(
                "Obunani tekshirib bo'lmadi (chat=%s): %s", channel.chat_id, error
            )
            continue

        status = member.status
        subscribed = status in _SUBSCRIBED_STATUSES or (
            status == "restricted" and getattr(member, "is_member", False)
        )
        if not subscribed:
            missing.append(channel.title or str(channel.chat_id))

    if missing:
        await callback.answer(
            t(
                lang,
                "subscription.check_missing",
                channels="\n".join(f"• {name}" for name in missing),
            ),
            show_alert=True,
        )
        return

    await callback.answer(t(lang, "subscription.success"))
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except TelegramBadRequest:
            pass
    await send_welcome(callback, session, user, lang, bot_username)


@router.message(Command("lang", "language"))
async def cmd_language(message: Message, lang) -> None:
    await message.answer(
        t(lang, "start.choose_language"),
        reply_markup=language_kb(),
    )


@router.message(Command("menu"))
async def cmd_menu(
    message: Message,
    session: AsyncSession,
    user: User,
    lang,
    bot_username: str = "",
) -> None:
    await send_welcome(message, session, user, lang, bot_username)


@router.message(Command("help"))
async def cmd_help(message: Message, lang) -> None:
    await message.answer(
        t(lang, "search.enter_title"),
    )
