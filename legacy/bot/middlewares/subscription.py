"""Majburiy obuna (force subscribe) middleware."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from html import escape
from typing import Any

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.config import settings
from bot.database.queries import admins as admins_q
from bot.database.queries import channels as channels_q
from bot.database.queries import settings as settings_q
from bot.i18n import normalize_lang, t
from bot.keyboards.inline import subscription_kb

logger = logging.getLogger(__name__)

_SUBSCRIBED_STATUSES = {"creator", "administrator", "member"}
_SKIP_PREFIXES = ("sc:", "lng:")
_CACHE_TTL = 300  # soniya


class SubscriptionMiddleware(BaseMiddleware):
    """Obuna bo'lmagan foydalanuvchini asosiy funksiyalardan to'sadi."""

    def __init__(self) -> None:
        self._cache: dict[tuple[int, int], float] = {}

    async def _is_subscribed(self, bot, chat_id: int, user_id: int) -> bool:
        key = (user_id, chat_id)
        now = time.monotonic()
        cached_until = self._cache.get(key)
        if cached_until is not None and cached_until > now:
            return True

        try:
            member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        except (TelegramBadRequest, TelegramForbiddenError):
            # Bot admin emas yoki kanal topilmadi — foydalanuvchini bloklamaymiz
            logger.warning("Obuna tekshirilmadi: chat=%s user=%s", chat_id, user_id)
            return True

        if member.status in _SUBSCRIBED_STATUSES:
            self._cache[key] = now + _CACHE_TTL
            return True
        if member.status == "restricted" and getattr(member, "is_member", False):
            self._cache[key] = now + _CACHE_TTL
            return True
        return False

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        effective = getattr(event, "event", event)
        if not isinstance(effective, (Message, CallbackQuery)):
            return await handler(event, data)

        session = data.get("session")
        user = data.get("user")
        bot = data.get("bot")
        lang = data.get("lang") or settings.default_language

        if session is None or user is None or bot is None:
            return await handler(event, data)

        # Admin/owner ni tekshirmaymiz
        if user.tg_id in settings.admin_id_set:
            return await handler(event, data)
        if await admins_q.get_by_tg_id(session, user.tg_id) is not None:
            return await handler(event, data)

        # Obuna tekshirish tugmasi va til tanlashni o'tkazamiz
        if (
            isinstance(effective, CallbackQuery)
            and effective.data
            and effective.data.startswith(_SKIP_PREFIXES)
        ):
            return await handler(event, data)

        # Telegram Stars to'lovi tasdiqlangach keladigan xabarni o'tkazamiz
        if isinstance(effective, Message) and effective.successful_payment is not None:
            return await handler(event, data)

        enabled = await settings_q.get_bool(
            session, "force_subscribe_enabled", default=True
        )
        if not enabled:
            return await handler(event, data)

        channels = await channels_q.list_force(session)
        if not channels:
            return await handler(event, data)

        for channel in channels:
            if not await self._is_subscribed(bot, channel.chat_id, user.tg_id):
                await self._send_prompt(effective, channels, lang, session)
                return None

        return await handler(event, data)

    async def _send_prompt(
        self, event: Message | CallbackQuery, channels, lang, session
    ) -> None:
        lines = "\n".join(
            f"• {escape(c.title or str(c.chat_id))}" for c in channels
        )
        lng = normalize_lang(lang)
        lang_code = getattr(lng, "value", lng)
        template = await settings_q.get_setting(
            session, f"force_subscribe_text_{lang_code}"
        )
        if template and template.strip():
            text = template.replace("{channels}", lines)
            if "{channels}" not in template:
                text = f"{text}\n\n{lines}"
        else:
            text = t(lng, "subscription.not_subscribed", channels=lines)
        keyboard = subscription_kb(channels, lang)

        try:
            if isinstance(event, CallbackQuery):
                if event.message is not None:
                    await event.message.answer(text, reply_markup=keyboard)
                else:
                    await event.bot.send_message(
                        chat_id=event.from_user.id, text=text, reply_markup=keyboard
                    )
                await event.answer()
            else:
                await event.answer(text, reply_markup=keyboard)
        except Exception:
            logger.exception("Obuna xabarini yuborishda xatolik")
