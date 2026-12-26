"""Serial qismlari handlerlari."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import User
from bot.database.queries import episodes as episodes_q
from bot.database.queries import movies as movies_q
from bot.handlers.common import safe_edit, show_premium_gate
from bot.i18n import t
from bot.keyboards.callbacks import EpisodeCB, MovieCB
from bot.keyboards.inline import episodes_kb
from bot.utils.access import can_access_episode
from bot.utils.formatting import episode_caption

router = Router(name="serials")


@router.callback_query(MovieCB.filter(F.action == "episodes"))
async def show_episodes(
    callback: CallbackQuery,
    callback_data: MovieCB,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    movie = await movies_q.get_by_id(session, callback_data.movie_id)
    if movie is None or not movie.is_active:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    episodes = await episodes_q.list_episodes(session, movie.id)
    if not episodes:
        await callback.answer(t(lang, "serial.no_episodes"), show_alert=True)
        return

    text = (
        f"📺 <b>{escape(movie.title)}</b>\n\n"
        f"{t(lang, 'serial.choose_episode')}"
    )
    keyboard = episodes_kb(
        movie,
        episodes,
        lang,
        src=callback_data.src,
        extra=callback_data.extra,
    )
    await safe_edit(callback, text, keyboard)
    await callback.answer()


@router.callback_query(EpisodeCB.filter())
async def watch_episode(
    callback: CallbackQuery,
    callback_data: EpisodeCB,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    episode = await episodes_q.get_episode(session, callback_data.episode_id)
    if episode is None or episode.movie_id != callback_data.movie_id:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    movie = await movies_q.get_by_id(session, episode.movie_id)
    if movie is None or not movie.is_active:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    if not await can_access_episode(session, user, movie, episode):
        await show_premium_gate(callback, lang, movie)
        return

    if not episode.video_file_id:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    caption = episode_caption(movie, episode, lang)
    try:
        if callback.message is not None:
            await callback.message.answer_video(
                video=episode.video_file_id,
                caption=caption,
                supports_streaming=True,
            )
        else:
            await callback.bot.send_video(
                chat_id=callback.from_user.id,
                video=episode.video_file_id,
                caption=caption,
                supports_streaming=True,
            )
    except TelegramBadRequest:
        await callback.answer(t(lang, "movie.not_available"), show_alert=True)
        return

    await episodes_q.register_episode_view(
        session, user_id=user.id, episode=episode, movie_id=movie.id
    )
    await callback.answer()
