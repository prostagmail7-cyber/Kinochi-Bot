"""Tizim handlerlari (yordamchi komandalar)."""

from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="system")


@router.message(Command("id"))
async def show_my_id(message: Message) -> None:
    """Foydalanuvchiga o'z Telegram ID sini ko'rsatadi."""
    if message.from_user is None:
        return
    await message.answer(
        f"🆔 Sizning Telegram ID: <code>{message.from_user.id}</code>"
    )
