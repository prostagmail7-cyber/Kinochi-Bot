"""Fast media delivery through Telegram file_ids stored in a private channel.

No movie is ever downloaded to the server. The bot copies admin uploads into
DB_CHANNEL_ID, keeps the returned file_id, and later sends that file_id to users.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardMarkup, Message

from bot.config import settings

logger = logging.getLogger(__name__)


class MediaStorageError(RuntimeError):
    """Raised when an upload cannot be stored in the private media channel."""


@dataclass(slots=True)
class CachedMedia:
    file_id: str
    media_type: Literal["video", "document", "photo"]
    stored_in_channel: bool


def extract_file_id(message: Message) -> tuple[str, Literal["video", "document", "photo"]] | None:
    if message.video:
        return message.video.file_id, "video"
    if message.animation:
        return message.animation.file_id, "video"
    if message.document:
        return message.document.file_id, "document"
    if message.photo:
        return message.photo[-1].file_id, "photo"
    return None


async def cache_media(bot: Bot, message: Message) -> CachedMedia:
    extracted = extract_file_id(message)
    if extracted is None:
        raise MediaStorageError("Video, hujjat yoki rasm yuboring.")

    original_id, original_type = extracted
    channel_id = settings.db_channel_id

    if not channel_id:
        logger.warning(
            "DB_CHANNEL_ID is not configured; storing the original file_id directly "
            "(copying to a private channel is strongly recommended)."
        )
        return CachedMedia(original_id, original_type, stored_in_channel=False)

    try:
        copied = await bot.copy_message(
            chat_id=channel_id,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
        )
    except (TelegramBadRequest, TelegramForbiddenError) as error:
        logger.exception("Could not copy media to DB channel %s", channel_id)
        raise MediaStorageError(
            "Bot videoni yopiq saqlash kanaliga nusxalay olmadi. "
            "DB_CHANNEL_ID ni tekshiring, botni admin qiling va post joylashga ruxsat bering."
        ) from error

    copied_extracted = extract_file_id(copied)
    if copied_extracted is None or copied_extracted[1] == "photo" and original_type != "photo":
        logger.warning("Copied message did not expose the expected media; using original id")
        return CachedMedia(original_id, original_type, stored_in_channel=False)

    file_id, media_type = copied_extracted
    return CachedMedia(file_id, media_type, stored_in_channel=True)


async def send_cached_video(
    bot: Bot,
    chat_id: int,
    file_id: str,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    protect_content: bool = False,
) -> Message:
    """Try video first, then document (Telegram file_ids are type-specific)."""
    try:
        return await bot.send_video(
            chat_id=chat_id,
            video=file_id,
            caption=caption,
            reply_markup=reply_markup,
            supports_streaming=True,
            protect_content=protect_content,
        )
    except TelegramBadRequest:
        logger.debug("send_video failed for cached file; falling back to send_document", exc_info=True)
        return await bot.send_document(
            chat_id=chat_id,
            document=file_id,
            caption=caption,
            reply_markup=reply_markup,
            protect_content=protect_content,
        )


async def send_cached_photo(
    bot: Bot,
    chat_id: int,
    file_id: str,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> Message:
    return await bot.send_photo(
        chat_id=chat_id,
        photo=file_id,
        caption=caption,
        reply_markup=reply_markup,
    )


async def validate_db_channel(bot: Bot) -> str:
    if not settings.db_channel_id:
        return "DB channel not configured (media will use direct file_ids)"
    try:
        chat = await bot.get_chat(settings.db_channel_id)
        member = await bot.get_chat_member(settings.db_channel_id, bot.id)
        status = getattr(member.status, "value", member.status)
        if status not in {"administrator", "creator"}:
            return f"DB channel '{chat.title}' found, but the bot is not an administrator"
        return f"DB channel ready: {chat.title} ({chat.id})"
    except Exception as error:  # noqa: BLE001 - startup diagnostics
        logger.warning("DB channel validation failed: %s", error)
        return f"DB channel invalid: {error}"
