"""Watchlist and watch history."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import User
from bot.database.queries import library as library_q
from bot.handlers.common import safe_edit_text
from bot.keyboards.main import BTN_HISTORY, BTN_SAVED
from bot.keyboards.movies import movie_list_keyboard
from bot.utils.formatting import format_dt, movie_short_line
from bot.utils.pagination import page_info

router = Router(name="library")


async def _saved_text(
    session: AsyncSession, user: User, page: int
) -> tuple[str, object]:
    rows, total = await library_q.list_saved(session, user.id, page=page)
    safe_page, pages = page_info(page, 8, total)
    if not rows and total and safe_page != page:
        rows, total = await library_q.list_saved(session, user.id, page=safe_page)
    if not rows:
        text = (
            "<b>💾 Sevimlilar</b>\n\n"
            "Sevimlilar ro‘yxati bo‘sh. Kinoni ochib, quyidagi tugmani bosing: "
            "<b>💾 Sevimlilarga saqlash</b>."
        )
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

        return text, InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔎 Kino qidirish", callback_data="menu:search")],
                [InlineKeyboardButton(text="🏠 Bosh menyu", callback_data="menu:home")],
            ]
        )
    text = (
        f"<b>💾 Sevimlilar</b> · {total} ta kino\n"
        f"<i>Sahifa {safe_page + 1}/{pages}</i>\n\n"
        + "\n".join(movie_short_line(item.movie) for item in rows)
    )
    movies = [item.movie for item in rows]
    return text, movie_list_keyboard(movies, page=safe_page, pages=pages, prefix="saved")


async def _history_text(
    session: AsyncSession, user: User, page: int
) -> tuple[str, object]:
    rows, total = await library_q.list_history(session, user.id, page=page)
    safe_page, pages = page_info(page, 8, total)
    if not rows and total and safe_page != page:
        rows, total = await library_q.list_history(session, user.id, page=safe_page)
    if not rows:
        text = (
            "<b>🕘 Tomosha tarixi</b>\n\n"
            "Hozircha tarix bo‘sh. Kino yoki serial tomosha qilsangiz, u "
            "tarixda ko‘rinadi."
        )
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

        return text, InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🎲 Tasodifiy tanlash", callback_data="browse:random")],
                [InlineKeyboardButton(text="🏠 Bosh menyu", callback_data="menu:home")],
            ]
        )
    lines: list[str] = []
    for item in rows:
        extra = ""
        if item.season and item.episode_number:
            extra = f" · S{item.season:02d}E{item.episode_number:02d}"
        if item.quality:
            extra += f" · {item.quality}"
        lines.append(
            f"{movie_short_line(item.movie)}\n"
            f"   <i>Oxirgi tomosha{extra} · {format_dt(item.watched_at)}</i>"
        )
    text = (
        f"<b>🕘 Tomosha tarixi</b> · {total} ta kino\n"
        f"<i>Sahifa {safe_page + 1}/{pages}</i>\n\n" + "\n\n".join(lines)
    )
    movies = [item.movie for item in rows]
    return text, movie_list_keyboard(movies, page=safe_page, pages=pages, prefix="history")


@router.message(Command("saved", "watchlist"))
@router.message(F.text == BTN_SAVED)
async def cmd_saved(message: Message, session: AsyncSession, user: User) -> None:
    text, markup = await _saved_text(session, user, 0)
    await message.answer(text, reply_markup=markup)


@router.message(Command("history"))
@router.message(F.text == BTN_HISTORY)
async def cmd_history(message: Message, session: AsyncSession, user: User) -> None:
    text, markup = await _history_text(session, user, 0)
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("saved:"))
async def saved_page(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    try:
        page = int(callback.data.split(":", 1)[1])
    except (ValueError, IndexError):
        page = 0
    text, markup = await _saved_text(session, user, max(0, page))
    await callback.answer()
    await safe_edit_text(callback, text, markup)


@router.callback_query(F.data.startswith("history:"))
async def history_page(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    try:
        page = int(callback.data.split(":", 1)[1])
    except (ValueError, IndexError):
        page = 0
    text, markup = await _history_text(session, user, max(0, page))
    await callback.answer()
    await safe_edit_text(callback, text, markup)
