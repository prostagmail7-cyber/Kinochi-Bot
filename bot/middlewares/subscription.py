"""Mandatory sponsor check for messages and callbacks."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.database.queries import sponsors as sponsors_q
from bot.services.subscription import subscription_service

logger = logging.getLogger(__name__)

_SKIP_CALLBACKS = ("sub:",)


class SubscriptionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        effective = getattr(event, "event", None)
        if not isinstance(effective, (Message, CallbackQuery)):
            if isinstance(event, (Message, CallbackQuery)):
                effective = event
            else:
                effective = (
                    getattr(event, "message", None)
                    or getattr(event, "callback_query", None)
                    or getattr(event, "inline_query", None)
                )
        if not isinstance(effective, (Message, CallbackQuery)):
            return await handler(event, data)

        session = data.get("session")
        user = data.get("user")
        bot = data.get("bot")
        if session is None or user is None or bot is None:
            return await handler(event, data)

        if data.get("is_admin") or data.get("is_owner"):
            return await handler(event, data)

        if isinstance(effective, CallbackQuery) and effective.data and effective.data.startswith(
            _SKIP_CALLBACKS
        ):
            return await handler(event, data)

        if isinstance(effective, Message) and effective.text:
            command = (effective.text.split(maxsplit=1)[0] or "").split("@", 1)[0]
            if command in {"/start", "/help", "/channels", "/subscription", "/id"}:
                return await handler(event, data)

        sponsors = await sponsors_q.list_active(session)
        if not sponsors:
            return await handler(event, data)

        try:
            missing = await subscription_service.missing_sponsors(
                bot, session, user.id, use_cache=True
            )
        except Exception:  # noqa: BLE001
            logger.exception("Subscription middleware failed")
            return await handler(event, data)

        if not missing:
            return await handler(event, data)

        text = subscription_service.join_text(missing)
        markup = subscription_service.join_markup(missing)
        try:
            if isinstance(effective, CallbackQuery):
                await effective.answer("Avval majburiy kanallarga a’zo bo‘ling.")
                await effective.bot.send_message(user.id, text, reply_markup=markup)
            else:
                await effective.answer(text, reply_markup=markup)
        except Exception:  # noqa: BLE001
            logger.exception("Could not send subscription prompt")
        return None
