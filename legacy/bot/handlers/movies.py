"""Kino kartochkasi va u bilan bog'liq amallar."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import SavedType, User
from bot.database.queries import movies as movies_q
from bot.database.queries import saved as saved_q
from bot.handlers.common import safe_edit, show_premium_gate
from bot.i18n import t
from bot.keyboards.callbacks import MovieCB
from bot.keyboards.inline import movie_card_kb, movies_list_kb
from bot.utils.access import can_access_movie
from bot.utils.formatting import movie_card_text, video_caption

router = Router(name="movies")


async def _load_movie(session: AsyncSession, movie_id: int):
    movie = await movies_q.get_by_id(session, movie_id)
    if movie is None or not movie.is_active:
        return None
    return movie


async def _send_video(callback: CallbackQuery, video: str, caption: str) -> bool:
    try:
        if callback.message is not None:
            await callback.message.answer_video(
                video=video, caption=caption, supports_streaming=True
            )
        else:
            await callback.bot.send_video(
                chat_id=callback.from_user.id,
                video=video,
                caption=caption,
                supports_streaming=True,
            )
        return True
    except TelegramBadRequest:
        return False


async def _card_keyboard(session, movie, user, lang, callback_data: MovieCB):
    is_saved = await saved_q.is_saved(
        session, user.id, movie.id, SavedType.FAVORITE
    )
    return movie_card_kb(
        movie,
        lang,
        is_saved=is_saved,
        is_serial=movie.is_serial,
        back_section=callback_data.src,
        back_page=callback_data.page,
        extra=callback_data.extra,
    )


# ------------------------------------------------------------------
#  Kartochkani ko'rsatish
# ------------------------------------------------------------------
@router.callback_query(MovieCB.filter(F.action == "view"))
async def show_card(
    callback: CallbackQuery,
    callback_data: MovieCB,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    movie = await _load_movie(session, callback_data.movie_id)
    if movie is None:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    keyboard = await _card_keyboard(session, movie, user, lang, callback_data)
    await safe_edit(callback, movie_card_text(movie, lang), keyboard)
    await callback.answer()


# ------------------------------------------------------------------
#  Ko'rish
# ------------------------------------------------------------------
@router.callback_query(MovieCB.filter(F.action == "watch"))
async def watch_movie(
    callback: CallbackQuery,
    callback_data: MovieCB,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    movie = await _load_movie(session, callback_data.movie_id)
    if movie is None:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    if not await can_access_movie(session, user, movie):
        await show_premium_gate(callback, lang, movie)
        return

    if not movie.video_file_id:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    if not await _send_video(
        callback, movie.video_file_id, video_caption(movie, lang)
    ):
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    await movies_q.register_view(session, user_id=user.id, movie_id=movie.id)
    await callback.answer()


# ------------------------------------------------------------------
#  Saqlash / keyinroq
# ------------------------------------------------------------------
@router.callback_query(MovieCB.filter(F.action.in_({"save", "unsave"})))
async def toggle_save(
    callback: CallbackQuery,
    callback_data: MovieCB,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    movie = await _load_movie(session, callback_data.movie_id)
    if movie is None:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    if callback_data.action == "save":
        await saved_q.add(session, user.id, movie.id, SavedType.FAVORITE)
        await callback.answer(t(lang, "movie.added_favorite"))
        is_saved = True
    else:
        await saved_q.remove(session, user.id, movie.id, SavedType.FAVORITE)
        await callback.answer(t(lang, "movie.removed_favorite"))
        is_saved = False

    if callback.message is not None:
        keyboard = movie_card_kb(
            movie,
            lang,
            is_saved=is_saved,
            is_serial=movie.is_serial,
            back_section=callback_data.src,
            back_page=callback_data.page,
            extra=callback_data.extra,
        )
        try:
            await callback.message.edit_reply_markup(reply_markup=keyboard)
        except TelegramBadRequest:
            pass


@router.callback_query(MovieCB.filter(F.action == "later"))
async def toggle_later(
    callback: CallbackQuery,
    callback_data: MovieCB,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    movie = await _load_movie(session, callback_data.movie_id)
    if movie is None:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    added = await saved_q.toggle(
        session, user.id, movie.id, SavedType.WATCH_LATER
    )
    key = "movie.added_later" if added else "favorites.removed"
    await callback.answer(t(lang, key))


# ------------------------------------------------------------------
#  Ulashish
# ------------------------------------------------------------------
@router.callback_query(MovieCB.filter(F.action == "share"))
async def share_movie(
    callback: CallbackQuery,
    callback_data: MovieCB,
    session: AsyncSession,
    lang,
    bot_username: str = "",
) -> None:
    movie = await _load_movie(session, callback_data.movie_id)
    if movie is None:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    link = f"https://t.me/{bot_username}?start=movie_{movie.id}"
    text = t(
        lang,
        "movie.share_text",
        title=escape(movie.title),
        bot_username=bot_username,
    )
    if callback.message is not None:
        await callback.message.answer(f"{text}\n\n{link}")
    await callback.answer()


# ------------------------------------------------------------------
#  O'xshash kinolar
# ------------------------------------------------------------------
@router.callback_query(MovieCB.filter(F.action == "similar"))
async def similar_movies(
    callback: CallbackQuery,
    callback_data: MovieCB,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    movie = await _load_movie(session, callback_data.movie_id)
    if movie is None:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    items = await movies_q.similar_movies(session, movie, limit=8)
    if not items:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return

    keyboard = movies_list_kb(
        items, lang, section=callback_data.src or "movies", page=1, total_pages=1
    )
    await safe_edit(callback, t(lang, "movie.similar"), keyboard)
    await callback.answer()
