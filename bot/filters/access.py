"""Two-level RBAC filters."""

from __future__ import annotations

from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject

from bot.config import settings


class IsOwner(BaseFilter):
    async def __call__(self, event: TelegramObject, **data) -> bool:
        if data.get("is_owner"):
            return True
        from_user = getattr(event, "from_user", None)
        return bool(from_user and from_user.id == settings.owner_id)


class IsAdmin(BaseFilter):
    async def __call__(self, event: TelegramObject, **data) -> bool:
        if data.get("is_admin"):
            return True
        from_user = getattr(event, "from_user", None)
        return bool(from_user and from_user.id == settings.owner_id)


class IsPrivate(BaseFilter):
    async def __call__(self, event: TelegramObject, **data) -> bool:
        chat = getattr(event, "chat", None)
        if chat is None:
            message = getattr(event, "message", None)
            chat = getattr(message, "chat", None)
        return bool(chat and chat.type == "private")
