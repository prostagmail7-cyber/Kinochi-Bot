"""Anti-spam (throttling) middleware."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, TelegramObject

from bot.config import settings
from bot.i18n import t


class ThrottlingMiddleware(BaseMiddleware):
    """Bir foydalanuvchidan ketma-ket so'rovlarni cheklaydi."""

    def __init__(self, rate: float = 0.4) -> None:
        self.rate = rate
        self._last: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        effective = getattr(event, "event", event)
        user = getattr(effective, "from_user", None)

        if user is not None and user.id not in settings.admin_id_set:
            now = time.monotonic()
            last = self._last.get(user.id, 0.0)
            if now - last < self.rate:
                if isinstance(effective, CallbackQuery):
                    try:
                        await effective.answer(
                            t(data.get("lang", "uz"), "errors.throttled"),
                            show_alert=False,
                        )
                    except Exception:
                        pass
                return None
            self._last[user.id] = now

            # Xotira o'sib ketmasligi uchun vaqti-vaqti bilan tozalash
            if len(self._last) > 50_000:
                cutoff = now - 60
                self._last = {k: v for k, v in self._last.items() if v >= cutoff}

        return await handler(event, data)
