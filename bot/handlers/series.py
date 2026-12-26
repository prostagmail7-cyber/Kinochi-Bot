"""Series season and episode pagination."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.queries import episodes as episodes_q
from bot.database.queries import movies as movies_q
from bot.handlers.common import safe_edit_text
from bot.keyboards.movies import episode_list_keyboard, seasons_keyboard
from bot.utils.formatting import episode_line, html
from bot.utils.pagination import page_info

router = Router(name="series")
PER_PAGE = 8


@router.callback_query(F.data.startswith("series:"))
async def series_menu(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        movie_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer("Serial noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None or not movie.is_series or not movie.is_active:
        await callback.answer("Serial topilmadi.", show_alert=True)
        return
    if not movie.seasons:
        await callback.answer("Hali qismlar qo‘shilmagan.", show_alert=True)
        return

    if len(movie.seasons) == 1:
        await _render_episodes(callback, session, movie, movie.seasons[0], 0)
        return

    await callback.answer()
    await safe_edit_text(
        callback,
        f"<b>📺 {html(movie.title)}</b>\n\nFaslni tanlang:",
        seasons_keyboard(movie),
    )


@router.callback_query(F.data.startswith("eps:"))
async def episodes_page(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        _, raw_movie, raw_season, raw_page = callback.data.split(":")
        movie_id = int(raw_movie)
        season = int(raw_season)
        page = int(raw_page)
    except (ValueError, IndexError):
        await callback.answer("Qismlar sahifasi noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None or not movie.is_active:
        await callback.answer("Serial topilmadi.", show_alert=True)
        return
    await _render_episodes(callback, session, movie, season, max(0, page))


async def _render_episodes(
    callback: CallbackQuery,
    session: AsyncSession,
    movie,
    season: int,
    page: int,
) -> None:
    episodes, total = await episodes_q.list_season(
        session, movie.id, season, page, PER_PAGE
    )
    safe_page, pages = page_info(page, PER_PAGE, total)
    if not episodes and total and safe_page != page:
        episodes, total = await episodes_q.list_season(
            session, movie.id, season, safe_page, PER_PAGE
        )
    if total == 0:
        await callback.answer("Bu faslda hali qismlar yo‘q.", show_alert=True)
        return

    text = (
        f"<b>📺 {html(movie.title)} · Fasl {season}</b>\n"
        f"<i>{total} ta qism · Sahifa {safe_page + 1}/{pages}</i>\n\n"
        + "\n".join(episode_line(episode) for episode in episodes)
    )
    await callback.answer()
    await safe_edit_text(
        callback,
        text,
        episode_list_keyboard(movie, season, episodes, safe_page, pages),
    )
