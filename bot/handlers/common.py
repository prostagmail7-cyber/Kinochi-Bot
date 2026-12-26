"""Shared UI helpers for handlers."""

from __future__ import annotations

import logging
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Movie, User
from bot.database.queries import library as library_q
from bot.database.queries import sponsors as sponsors_q
from bot.keyboards.main import inline_main_keyboard, reply_main_keyboard
from bot.services.media import send_cached_photo
from bot.services.subscription import subscription_service
from bot.utils.formatting import movie_caption

logger = logging.getLogger(__name__)


def home_text(user: User) -> str:
    name = escape(user.full_name.split()[0]) if user.full_name else "do‘stim"
    return (
        f"<b>🍿 Xush kelibsiz, {name}!</b>\n\n"
        "Katalogdan kino qidiring, tomosha qiling va sevimlilarga saqlang.\n\n"
        "🔎 Kod yoki nom orqali <b>qidirish</b>\n"
        "🎭 <b>Janr, yil yoki mamlakat</b> bo‘yicha izlash\n"
        "⭐ <b>Eng yuqori reytingli</b> va 🎲 <b>tasodifiy</b> kinolar\n"
        "📺 Seriallarni qismma-qism tomosha qiling\n"
        "💾 Kinolarni keyin ko‘rish uchun saqlang\n\n"
        "<i>Maslahat: istalgan chatda quyidagicha yozib kino ulashing</i> "
        "<code>@bot &lt;kino nomi&gt;</code>."
    )


async def send_home(
    bot: Bot,
    user: User,
    *,
    chat_id: int,
    is_admin: bool = False,
    is_owner: bool = False,
) -> Message:
    text = home_text(user)
    if user.ui_mode == "reply":
        return await bot.send_message(
            chat_id,
            text,
            reply_markup=reply_main_keyboard(is_admin=is_admin, is_owner=is_owner),
        )
    return await bot.send_message(
        chat_id,
        text,
        reply_markup=inline_main_keyboard(is_admin=is_admin, is_owner=is_owner),
    )


async def edit_home(
    callback: CallbackQuery,
    user: User,
    *,
    is_admin: bool = False,
    is_owner: bool = False,
) -> None:
    if callback.message is None:
        return
    try:
        await callback.message.edit_text(
            home_text(user),
            reply_markup=inline_main_keyboard(is_admin=is_admin, is_owner=is_owner),
        )
    except TelegramBadRequest:
        await callback.message.answer(
            home_text(user),
            reply_markup=inline_main_keyboard(is_admin=is_admin, is_owner=is_owner),
        )


async def require_subscription(
    bot: Bot, session: AsyncSession, user: User
) -> list:
    sponsors = await sponsors_q.list_active(session)
    if not sponsors:
        return []
    return await subscription_service.missing_sponsors(bot, session, user.id)


async def send_subscription_prompt(bot: Bot, chat_id: int, missing: list) -> None:
    await bot.send_message(
        chat_id,
        subscription_service.join_text(missing),
        reply_markup=subscription_service.join_markup(missing),
    )


async def send_movie_card(
    bot: Bot,
    session: AsyncSession,
    user: User,
    movie: Movie,
    *,
    chat_id: int,
    is_admin: bool = False,
) -> Message:
    saved = await library_q.is_saved(session, user.id, movie.id)
    from bot.keyboards.movies import movie_detail_keyboard

    markup = movie_detail_keyboard(movie, is_saved=saved, is_admin=is_admin)
    caption = movie_caption(movie, getattr(bot, "username", "") or "")
    if movie.poster_file_id:
        try:
            return await send_cached_photo(
                bot, chat_id, movie.poster_file_id, caption, markup
            )
        except TelegramBadRequest:
            logger.warning("Poster file_id was rejected for movie %s", movie.id)
    return await bot.send_message(
        chat_id,
        caption,
        reply_markup=markup,
        disable_web_page_preview=True,
    )


async def safe_edit_text(
    callback: CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    if callback.message is None:
        return
    try:
        await callback.message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest:
        await callback.message.answer(text, reply_markup=reply_markup)


async def safe_edit_markup(
    callback: CallbackQuery, reply_markup: InlineKeyboardMarkup | None
) -> None:
    if callback.message is None:
        return
    try:
        await callback.message.edit_reply_markup(reply_markup=reply_markup)
    except TelegramBadRequest:
        pass
