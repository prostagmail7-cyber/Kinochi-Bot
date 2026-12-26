"""Admin-specific movie card helpers."""

from __future__ import annotations

from aiogram import Bot
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Movie
from bot.database.queries import movies as movies_q
from bot.handlers.common import safe_edit_text
from bot.keyboards.admin import admin_movie_keyboard
from bot.utils.formatting import movie_caption


def admin_movie_text(movie: Movie) -> str:
    status = "🟢 faol" if movie.is_active else "🔴 yashirilgan"
    vip = " · 🔒 VIP" if movie.is_vip else ""
    qualities = "/".join(movie.available_qualities) or "fayllar yo‘q"
    return (
        movie_caption(movie, "", limit=260)
        + "\n\n"
        + f"<b>Admin:</b> {status}{vip} · 👁 {movie.views:,} ta tomosha · "
        f"💎 {qualities} · 🎞 {len(movie.episodes)} ta qism"
    )


async def send_admin_movie(
    bot: Bot,
    session: AsyncSession,
    movie_id: int,
    chat_id: int,
    *,
    is_owner: bool = False,
) -> Message | None:
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await bot.send_message(chat_id, "Kino topilmadi.")
        return None
    return await bot.send_message(
        chat_id,
        admin_movie_text(movie),
        reply_markup=admin_movie_keyboard(movie, is_owner=is_owner),
    )


async def edit_admin_movie(
    callback: CallbackQuery,
    session: AsyncSession,
    movie_id: int,
    *,
    is_owner: bool = False,
) -> None:
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await callback.answer("Kino topilmadi.", show_alert=True)
        return
    await safe_edit_text(
        callback,
        admin_movie_text(movie),
        admin_movie_keyboard(movie, is_owner=is_owner),
    )
