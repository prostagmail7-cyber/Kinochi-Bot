"""Bosh menyu, search menu and settings keyboards."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

BTN_SEARCH = "🔎 Qidirish"
BTN_GENRES = "🎭 Janrlar"
BTN_TOP = "⭐ Eng yuqori reytingli"
BTN_RANDOM = "🎲 Tasodifiy kino"
BTN_SAVED = "💾 Sevimlilar"
BTN_HISTORY = "🕘 Tarix"
BTN_SETTINGS = "⚙️ Sozlamalar"
BTN_HELP = "ℹ️ Yordam"
BTN_ADMIN = "🛠 Admin paneli"
BTN_OWNER = "👑 Egasi paneli"

REPLY_BUTTONS = {
    BTN_SEARCH,
    BTN_GENRES,
    BTN_TOP,
    BTN_RANDOM,
    BTN_SAVED,
    BTN_HISTORY,
    BTN_SETTINGS,
    BTN_HELP,
}


def reply_main_keyboard(is_admin: bool = False, is_owner: bool = False) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = [
        [KeyboardButton(text=BTN_SEARCH), KeyboardButton(text=BTN_GENRES)],
        [KeyboardButton(text=BTN_TOP), KeyboardButton(text=BTN_RANDOM)],
        [KeyboardButton(text=BTN_SAVED), KeyboardButton(text=BTN_HISTORY)],
        [KeyboardButton(text=BTN_SETTINGS), KeyboardButton(text=BTN_HELP)],
    ]
    if is_owner:
        rows.append([KeyboardButton(text=BTN_OWNER), KeyboardButton(text=BTN_ADMIN)])
    elif is_admin:
        rows.append([KeyboardButton(text=BTN_ADMIN)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)


def remove_keyboard() -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove()


def inline_main_keyboard(is_admin: bool = False, is_owner: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=BTN_SEARCH, callback_data="menu:search")],
        [
            InlineKeyboardButton(text=BTN_GENRES, callback_data="browse:genres"),
            InlineKeyboardButton(text="📅 Yillar", callback_data="browse:years"),
        ],
        [
            InlineKeyboardButton(text="🌍 Mamlakatlar", callback_data="browse:countries"),
            InlineKeyboardButton(text=BTN_TOP, callback_data="browse:top:0"),
        ],
        [
            InlineKeyboardButton(text=BTN_RANDOM, callback_data="browse:random"),
            InlineKeyboardButton(text=BTN_SAVED, callback_data="saved:0"),
        ],
        [
            InlineKeyboardButton(text=BTN_HISTORY, callback_data="history:0"),
            InlineKeyboardButton(text=BTN_SETTINGS, callback_data="settings:home"),
        ],
        [InlineKeyboardButton(text=BTN_HELP, callback_data="menu:help")],
    ]
    if is_owner:
        rows.append(
            [
                InlineKeyboardButton(text=BTN_OWNER, callback_data="owner:home"),
                InlineKeyboardButton(text=BTN_ADMIN, callback_data="admin:home"),
            ]
        )
    elif is_admin:
        rows.append([InlineKeyboardButton(text=BTN_ADMIN, callback_data="admin:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def search_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔤 Nomi / Kodi", callback_data="menu:search"),
                InlineKeyboardButton(text=BTN_GENRES, callback_data="browse:genres"),
            ],
            [
                InlineKeyboardButton(text="📅 Yil", callback_data="browse:years"),
                InlineKeyboardButton(text="🌍 Mamlakat", callback_data="browse:countries"),
            ],
            [
                InlineKeyboardButton(text=BTN_TOP, callback_data="browse:top:0"),
                InlineKeyboardButton(text=BTN_RANDOM, callback_data="browse:random"),
            ],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="menu:home")],
        ]
    )


def settings_keyboard(ui_mode: str) -> InlineKeyboardMarkup:
    toggle = "Pastki tugmalarga o‘tish" if ui_mode == "inline" else "Xabar ichidagi menyuga o‘tish"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🔁 {toggle}", callback_data="settings:toggle_ui")],
            [InlineKeyboardButton(text="⭐ VIP haqida ma’lumot", callback_data="settings:vip")],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="menu:home")],
        ]
    )
