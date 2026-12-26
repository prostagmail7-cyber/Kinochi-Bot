"""Light spam protection for ordinary users."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.config import settings


class ThrottlingMiddleware(BaseMiddleware):
    def __init__(self, interval: float = 0.35) -> None:
        self._interval = interval
        self._last: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if data.get("is_admin") or data.get("is_owner"):
            return await handler(event, data)

        effective = getattr(event, "event", None)
        if not isinstance(effective, (Message, CallbackQuery)):
            if isinstance(event, (Message, CallbackQuery)):
                effective = event
            else:
                effective = getattr(event, "message", None) or getattr(
                    event, "callback_query", None
                )
        from_user = data.get("event_from_user") or getattr(effective, "from_user", None)
        if from_user is None:
            return await handler(event, data)
        if from_user.id == settings.owner_id or from_user.id in settings.admin_id_set:
            return await handler(event, data)

        now = time.monotonic()
        last = self._last.get(from_user.id, 0.0)
        if now - last < self._interval:
            if isinstance(effective, CallbackQuery):
                await effective.answer("Biroz sekinroq bosing.", show_alert=False)
            return None
        self._last[from_user.id] = now
        if len(self._last) > 10_000:
            self._last.clear()
        return await handler(event, data)
