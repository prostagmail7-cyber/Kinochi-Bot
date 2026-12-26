"""Keyboard building helpers."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.utils.pagination import Page


def page_row(prefix: str, page: Page) -> list[InlineKeyboardButton]:
    row: list[InlineKeyboardButton] = []
    if page.has_prev:
        row.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"{prefix}:{page.page - 1}"))
    row.append(
        InlineKeyboardButton(
            text=f"{page.page + 1}/{page.pages}", callback_data="noop"
        )
    )
    if page.has_next:
        row.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"{prefix}:{page.page + 1}"))
    return row


def back_button(callback_data: str = "menu:home", text: str = "⬅️ Orqaga") -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=callback_data)


def markup(*rows: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[row for row in rows if row])
