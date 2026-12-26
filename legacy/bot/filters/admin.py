"""Rol filterlari: admin / owner."""

from __future__ import annotations

from typing import Any

from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject

from bot.config import settings
from bot.database.models import AdminRole
from bot.database.queries import admins as admins_q


def _get_user(event: TelegramObject) -> Any:
    return getattr(event, "from_user", None)


class IsAdmin(BaseFilter):
    """Foydalanuvchi admin (yoki owner) ekanligini tekshiradi."""

    async def __call__(self, event: TelegramObject, **data: Any) -> bool:
        user = _get_user(event)
        if user is None:
            return False
        if user.id in settings.admin_id_set:
            return True

        session = data.get("session")
        if session is None:
            return False
        return await admins_q.get_by_tg_id(session, user.id) is not None


class IsOwner(BaseFilter):
    """Faqat owner uchun."""

    async def __call__(self, event: TelegramObject, **data: Any) -> bool:
        user = _get_user(event)
        if user is None:
            return False
        if settings.owner_id and user.id == settings.owner_id:
            return True

        session = data.get("session")
        if session is None:
            return False
        admin = await admins_q.get_by_tg_id(session, user.id)
        return admin is not None and admin.role == AdminRole.OWNER
