"""Global xatolarni ushlash middleware."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.i18n import t

logger = logging.getLogger(__name__)


class ErrorMiddleware(BaseMiddleware):
    """Har qanday kutilmagan xatoni log qiladi va foydalanuvchiga xabar beradi."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except Exception as exc:
            logger.exception("Handler xatosi: %s", exc)
            effective = getattr(event, "event", event)
            lang = data.get("lang", "uz")
            text = t(lang, "errors.generic")
            try:
                if isinstance(effective, CallbackQuery):
                    await effective.answer(text, show_alert=True)
                elif isinstance(effective, Message):
                    await effective.answer(text)
            except Exception:
                pass
            return None
