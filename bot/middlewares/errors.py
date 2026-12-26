"""Final safety net for handler exceptions."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import CallbackQuery, Message, TelegramObject

logger = logging.getLogger(__name__)


class ErrorMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except TelegramForbiddenError:
            logger.info("User blocked the bot")
            return None
        except Exception:  # noqa: BLE001
            logger.exception("Unhandled handler error")
            effective = getattr(event, "event", None)
            if not isinstance(effective, (Message, CallbackQuery)):
                if isinstance(event, (Message, CallbackQuery)):
                    effective = event
                else:
                    effective = getattr(event, "message", None) or getattr(
                        event, "callback_query", None
                    )
            try:
                if isinstance(effective, CallbackQuery):
                    await effective.answer(
                        "Xatolik yuz berdi. Qayta urinib ko‘ring.", show_alert=True
                    )
                elif isinstance(effective, Message):
                    await effective.answer(
                        "⚠️ Xatolik yuz berdi. Birozdan keyin qayta urinib ko‘ring."
                    )
            except Exception:  # noqa: BLE001
                logger.debug("Could not notify user about the error", exc_info=True)
            return None
