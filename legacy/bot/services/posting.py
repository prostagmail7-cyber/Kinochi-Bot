"""Post kanallarga kino/serial joylash xizmati."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Channel, Movie
from bot.database.queries import channels as channels_q
from bot.database.queries import episodes as episodes_q
from bot.database.queries import movies as movies_q
from bot.i18n import normalize_lang, t
from bot.utils.formatting import post_caption

logger = logging.getLogger(__name__)

ERROR_FORBIDDEN = "forbidden"
ERROR_TOO_LONG = "too_long"
ERROR_GENERIC = "generic"


@dataclass(slots=True)
class ChannelPostResult:
    channel_id: int
    title: str
    ok: bool
    error: str | None = None


@dataclass(slots=True)
class PostResult:
    total: int = 0
    sent: int = 0
    failed: int = 0
    results: list[ChannelPostResult] = field(default_factory=list)

    @property
    def no_channels(self) -> bool:
        return self.total == 0


def post_keyboard(movie: Movie, lang, bot_username: str) -> InlineKeyboardMarkup | None:
    """Postdagi «Kinoni ochish» tugmasi."""
    if not bot_username:
        return None
    lng = normalize_lang(lang)
    url = f"https://t.me/{bot_username}?start=movie_{movie.id}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lng, "post.open"), url=url)]
        ]
    )


async def _send_once(
    bot: Bot,
    channel: Channel,
    movie: Movie,
    caption: str,
    keyboard: InlineKeyboardMarkup | None,
) -> bool:
    if movie.poster_file_id:
        try:
            await bot.send_photo(
                chat_id=channel.chat_id,
                photo=movie.poster_file_id,
                caption=caption,
                reply_markup=keyboard,
            )
            return True
        except TelegramBadRequest as error:
            text = str(error).lower()
            if "caption" not in text and "too long" not in text:
                raise
            logger.warning(
                "Poster caption juda uzun, matn sifatida yuboriladi: %s", channel.chat_id
            )
    await bot.send_message(
        chat_id=channel.chat_id,
        text=caption,
        reply_markup=keyboard,
        disable_web_page_preview=True,
    )
    return True


async def _send_to_channel(
    bot: Bot,
    channel: Channel,
    movie: Movie,
    caption: str,
    keyboard: InlineKeyboardMarkup | None,
) -> ChannelPostResult:
    title = channel.title or str(channel.chat_id)
    for attempt in range(2):
        try:
            await _send_once(bot, channel, movie, caption, keyboard)
            return ChannelPostResult(channel.chat_id, title, True)
        except TelegramRetryAfter as error:
            if attempt == 0:
                await asyncio.sleep(error.retry_after + 1)
                continue
            return ChannelPostResult(channel.chat_id, title, False, ERROR_GENERIC)
        except TelegramForbiddenError:
            return ChannelPostResult(channel.chat_id, title, False, ERROR_FORBIDDEN)
        except TelegramBadRequest as error:
            message = str(error).lower()
            code = ERROR_TOO_LONG if "too long" in message else ERROR_GENERIC
            logger.warning("Kanalga post xatosi (%s): %s", channel.chat_id, error)
            return ChannelPostResult(channel.chat_id, title, False, code)
        except Exception:  # pragma: no cover - tarmoq xatolari
            logger.exception("Kanalga post yuborishda kutilmagan xato")
            return ChannelPostResult(channel.chat_id, title, False, ERROR_GENERIC)
    return ChannelPostResult(channel.chat_id, title, False, ERROR_GENERIC)


async def post_movie(
    bot: Bot,
    session: AsyncSession,
    movie: Movie,
    *,
    lang="uz",
    bot_username: str = "",
) -> PostResult:
    """Kinoni barcha faol post kanallarga yuboradi."""
    lng = normalize_lang(lang)
    channels = await channels_q.list_post(session)
    result = PostResult(total=len(channels))
    if not channels:
        return result

    # Relationshiplar (janrlar, qismlar) yuklangan nusxasini olamiz
    fresh = await movies_q.get_by_id(session, movie.id)
    if fresh is not None:
        movie = fresh

    episodes_count = (
        await episodes_q.count_episodes(session, movie.id) if movie.is_serial else 0
    )
    caption = post_caption(movie, lng, bot_username, episodes_count=episodes_count)
    keyboard = post_keyboard(movie, lng, bot_username)

    for channel in channels:
        channel_result = await _send_to_channel(
            bot, channel, movie, caption, keyboard
        )
        result.results.append(channel_result)
        if channel_result.ok:
            result.sent += 1
        else:
            result.failed += 1

    logger.info(
        "Post: movie=%s sent=%s failed=%s", movie.code, result.sent, result.failed
    )
    return result


__all__ = [
    "ChannelPostResult",
    "ERROR_FORBIDDEN",
    "ERROR_GENERIC",
    "ERROR_TOO_LONG",
    "PostResult",
    "post_keyboard",
    "post_movie",
]
