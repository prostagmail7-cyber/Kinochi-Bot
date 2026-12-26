"""Foydalanuvchini DB da upsert qiladi va tilni data ga qo'yadi."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from bot.database.queries import users as users_q
from bot.i18n import normalize_lang

logger = logging.getLogger(__name__)


class UserMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        effective = getattr(event, "event", event)
        from_user = getattr(effective, "from_user", None)
        session = data.get("session")

        if from_user is not None and session is not None and not getattr(from_user, "is_bot", False):
            try:
                user = await users_q.get_or_create(
                    session,
                    tg_id=from_user.id,
                    full_name=from_user.full_name or "",
                    username=from_user.username,
                )
                data["user"] = user
                data["lang"] = normalize_lang(user.language)
            except Exception:
                logger.exception("UserMiddleware: foydalanuvchini saqlashda xato")

        return await handler(event, data)
