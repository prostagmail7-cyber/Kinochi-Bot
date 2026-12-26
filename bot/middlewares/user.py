"""Create/update the Telegram user and resolve admin privileges."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from bot.config import settings
from bot.database.queries import admins as admins_q
from bot.database.queries import users as users_q

logger = logging.getLogger(__name__)


class UserMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        effective = getattr(event, "event", event)
        from_user = data.get("event_from_user") or getattr(effective, "from_user", None)
        session = data.get("session")

        if from_user is not None and session is not None and not from_user.is_bot:
            try:
                user = await users_q.get_or_create(
                    session,
                    user_id=from_user.id,
                    full_name=from_user.full_name or "",
                    username=from_user.username,
                )
                data["user"] = user
                data["is_owner"] = from_user.id == settings.owner_id
                data["is_admin"] = data["is_owner"] or await admins_q.is_admin(
                    session, from_user.id
                )
            except Exception:  # noqa: BLE001
                logger.exception("Could not upsert user %s", from_user.id)

        return await handler(event, data)
