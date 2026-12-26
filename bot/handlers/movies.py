"""Movie cards, watchlist toggles, quality selection and playback."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.models import Episode, Movie, User
from bot.database.queries import episodes as episodes_q
from bot.database.queries import library as library_q
from bot.database.queries import movies as movies_q
from bot.database.queries import settings as settings_q
from bot.handlers.common import safe_edit_markup, safe_edit_text, send_movie_card
from bot.keyboards.movies import movie_detail_keyboard, player_keyboard, quality_keyboard
from bot.services.media import send_cached_video
from bot.utils.formatting import (
    episode_caption,
    file_for_episode_quality,
    file_for_movie_quality,
    html,
    movie_play_caption,
    quality_from_key,
)

logger = logging.getLogger(__name__)
router = Router(name="movies")


async def _vip_blocked(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    movie: Movie,
    is_admin: bool,
) -> bool:
    if not movie.is_vip or is_admin or user.premium_active:
        return False
    enabled = await settings_q.get_bool(session, "vip_enabled", True)
    if not enabled:
        return False
    price = await settings_q.get_value(session, "vip_price", settings.vip_price)
    if price == "Contact support for details":
        price = "Batafsil ma’lumot uchun adminga murojaat qiling"
    contact = await settings_q.get_value(session, "vip_contact", settings.contact)
    await callback.answer("🔒 Bu VIP kino.", show_alert=True)
    from bot.utils.formatting import html

    await callback.bot.send_message(
        user.id,
        "<b>🔒 VIP kino</b>\n\n"
        "Bu kino faqat VIP foydalanuvchilar uchun.\n\n"
        f"Narxi: {html(price) or 'adminga murojaat qiling'}\n"
        f"Aloqa: {html(contact) or 'ko‘rsatilmagan'}",
    )
    return True


async def _send_episode(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    episode: Episode,
    quality: str,
    *,
    is_admin: bool = False,
) -> None:
    movie = episode.movie
    if not movie.is_active and not is_admin:
        await callback.answer("Bu kino hozircha mavjud emas.", show_alert=True)
        return

    file_id = file_for_episode_quality(episode, quality)
    if not file_id:
        await callback.answer("Bu sifatdagi video mavjud emas.", show_alert=True)
        return
    if await _vip_blocked(callback, session, user, movie, is_admin):
        return

    next_episode = await episodes_q.next_episode(session, episode)
    await callback.answer(f"▶️ {quality}")
    try:
        await send_cached_video(
            callback.bot,
            user.id,
            file_id,
            episode_caption(movie, episode, quality),
            player_keyboard(movie, episode, next_episode, quality),
        )
    except TelegramBadRequest:
        logger.exception("Cached episode media failed (episode=%s)", episode.id)
        await callback.bot.send_message(
            user.id,
            "⚠️ Video mavjud emas. Qayta yuklash uchun adminga xabar bering.",
        )
        return

    await episodes_q.increment_views(session, episode.id)
    await movies_q.increment_views(session, movie.id)
    await library_q.record_watch(session, user.id, movie, episode, quality)


async def _send_movie(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    movie: Movie,
    quality: str,
    *,
    is_admin: bool = False,
) -> None:
    if not movie.is_active and not is_admin:
        await callback.answer("Bu kino hozircha mavjud emas.", show_alert=True)
        return
    file_id = file_for_movie_quality(movie, quality)
    if not file_id:
        await callback.answer("Bu sifatdagi video mavjud emas.", show_alert=True)
        return
    if await _vip_blocked(callback, session, user, movie, is_admin):
        return

    await callback.answer(f"▶️ {quality}")
    try:
        await send_cached_video(
            callback.bot,
            user.id,
            file_id,
            movie_play_caption(movie, quality),
            player_keyboard(movie, None, None, quality),
        )
    except TelegramBadRequest:
        logger.exception("Cached movie media failed (movie=%s)", movie.id)
        await callback.bot.send_message(
            user.id,
            "⚠️ Video mavjud emas. Qayta yuklash uchun adminga xabar bering.",
        )
        return

    await movies_q.increment_views(session, movie.id)
    await library_q.record_watch(session, user.id, movie, None, quality)


@router.callback_query(F.data.startswith("movie:"))
async def movie_detail(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    is_admin: bool = False,
) -> None:
    try:
        movie_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer("Kino kodi noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None or (not movie.is_active and not is_admin):
        await callback.answer("Kino topilmadi.", show_alert=True)
        return
    await callback.answer()
    await send_movie_card(
        callback.bot,
        session,
        user,
        movie,
        chat_id=user.id,
        is_admin=is_admin,
    )


@router.callback_query(F.data.startswith("save:") | F.data.startswith("unsave:"))
async def toggle_save(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    is_admin: bool = False,
) -> None:
    try:
        action, raw_id = callback.data.split(":", 1)
        movie_id = int(raw_id)
    except (ValueError, AttributeError):
        await callback.answer("So‘rov noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await callback.answer("Kino topilmadi.", show_alert=True)
        return

    saved = await library_q.toggle_saved(session, user.id, movie.id)
    await callback.answer(
        "💾 Sevimlilarga qo‘shildi." if saved else "Sevimlilardan o‘chirildi."
    )
    await safe_edit_markup(
        callback,
        movie_detail_keyboard(movie, is_saved=saved, is_admin=is_admin),
    )


@router.callback_query(F.data.startswith("quality:m:"))
async def movie_quality(
    callback: CallbackQuery, session: AsyncSession, user: User
) -> None:
    try:
        movie_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Kino kodi noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None or not movie.is_active:
        await callback.answer("Kino topilmadi.", show_alert=True)
        return
    if not movie.available_qualities:
        await callback.answer("Bu kino uchun hali video yuklanmagan.", show_alert=True)
        return
    await callback.answer()
    await safe_edit_text(
        callback,
        f"<b>🎬 {html(movie.title)}</b>\n\nVideo sifatini tanlang:",
        quality_keyboard(movie),
    )


@router.callback_query(F.data.startswith("quality:e:"))
async def episode_quality(
    callback: CallbackQuery, session: AsyncSession, user: User
) -> None:
    try:
        episode_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Qism noto‘g‘ri.", show_alert=True)
        return
    episode = await episodes_q.get(session, episode_id)
    if episode is None or not episode.movie.is_active:
        await callback.answer("Qism topilmadi.", show_alert=True)
        return
    if not episode.available_qualities:
        await callback.answer("Bu qism uchun hali video yuklanmagan.", show_alert=True)
        return
    await callback.answer()
    await safe_edit_text(
        callback,
        f"<b>📺 {html(episode.movie.title)} — {episode.label}</b>\n\nVideo sifatini tanlang:",
        quality_keyboard(episode.movie, episode=episode),
    )


@router.callback_query(F.data.startswith("play:m:"))
async def play_movie(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    is_admin: bool = False,
) -> None:
    try:
        _, _, raw_id, raw_quality = callback.data.split(":")
        movie_id = int(raw_id)
        quality = quality_from_key(raw_quality)
    except (ValueError, IndexError):
        await callback.answer("Tomosha qilish so‘rovi noto‘g‘ri.", show_alert=True)
        return
    if quality is None:
        await callback.answer("Video sifati noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await callback.answer("Kino topilmadi.", show_alert=True)
        return
    await _send_movie(callback, session, user, movie, quality, is_admin=is_admin)


@router.callback_query(F.data.startswith("play:e:"))
async def play_episode(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    is_admin: bool = False,
) -> None:
    try:
        _, _, raw_id, raw_quality = callback.data.split(":")
        episode_id = int(raw_id)
        quality = quality_from_key(raw_quality)
    except (ValueError, IndexError):
        await callback.answer("Tomosha qilish so‘rovi noto‘g‘ri.", show_alert=True)
        return
    if quality is None:
        await callback.answer("Video sifati noto‘g‘ri.", show_alert=True)
        return
    episode = await episodes_q.get(session, episode_id)
    if episode is None:
        await callback.answer("Qism topilmadi.", show_alert=True)
        return
    await _send_episode(
        callback, session, user, episode, quality, is_admin=is_admin
    )


@router.callback_query(F.data.startswith("next:"))
async def next_episode(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    is_admin: bool = False,
) -> None:
    try:
        _, raw_id, raw_quality = callback.data.split(":")
        current_id = int(raw_id)
        quality = quality_from_key(raw_quality)
    except (ValueError, IndexError):
        await callback.answer("So‘rov noto‘g‘ri.", show_alert=True)
        return
    if quality is None:
        await callback.answer("Video sifati noto‘g‘ri.", show_alert=True)
        return
    current = await episodes_q.get(session, current_id)
    if current is None:
        await callback.answer("Qism topilmadi.", show_alert=True)
        return
    following = await episodes_q.next_episode(session, current)
    if following is None:
        await callback.answer("🎉 Bu hozircha mavjud oxirgi qism edi.", show_alert=True)
        return
    if following.available_qualities and quality not in following.available_qualities:
        quality = following.available_qualities[-1]
    await _send_episode(
        callback, session, user, following, quality, is_admin=is_admin
    )
