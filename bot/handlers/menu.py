"""Home and help callbacks."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.database.models import User
from bot.handlers.common import edit_home, safe_edit_text
from bot.handlers.start import HELP_TEXT
from bot.keyboards.main import BTN_HELP

router = Router(name="menu")


@router.callback_query(F.data == "menu:home")
async def home_callback(
    callback: CallbackQuery,
    user: User,
    is_admin: bool = False,
    is_owner: bool = False,
) -> None:
    await callback.answer()
    await edit_home(callback, user, is_admin=is_admin, is_owner=is_owner)


@router.callback_query(F.data == "menu:help")
async def help_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    await safe_edit_text(
        callback,
        HELP_TEXT,
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="menu:home")]
            ]
        ),
    )


@router.message(F.text == BTN_HELP)
async def help_message(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.callback_query(F.data == "noop")
async def noop(callback: CallbackQuery) -> None:
    await callback.answer()
