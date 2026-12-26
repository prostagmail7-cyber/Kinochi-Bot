"""Formatted movie cards for public Telegram channels."""

from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Movie
from bot.database.queries import sponsors as sponsors_q
from bot.utils.formatting import deep_link, movie_caption

logger = logging.getLogger(__name__)


def card_markup(bot_username: str, movie: Movie) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="▶️ Watch in bot",
                    url=deep_link(bot_username, movie.id),
                )
            ]
        ]
    )


async def post_movie(
    bot: Bot,
    session: AsyncSession,
    movie: Movie,
    bot_username: str,
    *,
    include_inactive: bool = False,
) -> tuple[int, list[str]]:
    channels = await sponsors_q.list_post_channels(session, active_only=not include_inactive)
    if not channels:
        return 0, ["No active post channels configured."]

    caption = movie_caption(movie, bot_username, limit=420)
    markup = card_markup(bot_username, movie)
    sent = 0
    errors: list[str] = []

    for channel in channels:
        try:
            if movie.poster_file_id:
                try:
                    await bot.send_photo(
                        chat_id=channel.chat_id,
                        photo=movie.poster_file_id,
                        caption=caption,
                        reply_markup=markup,
                    )
                except TelegramBadRequest:
                    await bot.send_message(
                        chat_id=channel.chat_id,
                        text=caption,
                        reply_markup=markup,
                        disable_web_page_preview=True,
                    )
            else:
                await bot.send_message(
                    chat_id=channel.chat_id,
                    text=caption,
                    reply_markup=markup,
                    disable_web_page_preview=True,
                )
            sent += 1
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            logger.warning("Post failed for channel %s: %s", channel.chat_id, error)
            errors.append(f"{channel.title or channel.chat_id}: {error}")
        except Exception as error:  # noqa: BLE001
            logger.exception("Unexpected post failure for %s", channel.chat_id)
            errors.append(f"{channel.title or channel.chat_id}: {error}")

    return sent, errors
