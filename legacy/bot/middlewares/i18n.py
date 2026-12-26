"""Til (i18n) middleware: data["lang"] va data["_"] ni ta'minlaydi."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from bot.config import settings
from bot.i18n import normalize_lang, t


class I18nMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        lang = data.get("lang")
        if lang is None:
            lang = normalize_lang(settings.default_language)
        data["lang"] = lang
        data["_"] = lambda key, **kwargs: t(lang, key, **kwargs)
        return await handler(event, data)
