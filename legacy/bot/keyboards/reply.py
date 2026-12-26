"""Reply (pastki) klaviaturalar."""

from __future__ import annotations

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from bot.i18n import t, normalize_lang


def _btn(text: str) -> KeyboardButton:
    return KeyboardButton(text=text)


def main_menu_kb(lang, *, is_admin: bool = False, is_owner: bool = False) -> ReplyKeyboardMarkup:
    """Asosiy menyu (AsilMedia uslubida)."""
    lng = normalize_lang(lang)
    rows: list[list[KeyboardButton]] = [
        [_btn(t(lng, "menu.movies")), _btn(t(lng, "menu.search"))],
        [_btn(t(lng, "menu.top")), _btn(t(lng, "menu.favorites"))],
        [_btn(t(lng, "menu.serials")), _btn(t(lng, "menu.genres"))],
        [_btn(t(lng, "menu.profile")), _btn(t(lng, "menu.premium"))],
        [_btn(t(lng, "menu.support")), _btn(t(lng, "menu.language"))],
    ]
    if is_owner:
        rows.append([_btn(t(lng, "menu.owner"))])
    elif is_admin:
        rows.append([_btn(t(lng, "menu.admin"))])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        input_field_placeholder=t(lng, "menu.search"),
    )


def admin_menu_kb(lang) -> ReplyKeyboardMarkup:
    lng = normalize_lang(lang)
    rows = [
        [_btn(t(lng, "admin.add_movie")), _btn(t(lng, "admin.add_serial"))],
        [_btn(t(lng, "admin.edit_movie")), _btn(t(lng, "admin.delete_movie"))],
        [_btn(t(lng, "menu.movies_list")), _btn(t(lng, "menu.find_code"))],
        [_btn(t(lng, "admin.post")), _btn(t(lng, "admin.broadcast"))],
        [_btn(t(lng, "admin.stats")), _btn(t(lng, "common.main_menu"))],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def owner_menu_kb(lang) -> ReplyKeyboardMarkup:
    lng = normalize_lang(lang)
    rows = [
        [_btn(t(lng, "owner.admins")), _btn(t(lng, "owner.channels_force"))],
        [_btn(t(lng, "owner.channels_post")), _btn(t(lng, "owner.pricing"))],
        [_btn(t(lng, "owner.promo")), _btn(t(lng, "owner.settings"))],
        [_btn(t(lng, "owner.stats")), _btn(t(lng, "owner.logs"))],
        [_btn(t(lng, "common.main_menu"))],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def cancel_kb(lang) -> ReplyKeyboardMarkup:
    lng = normalize_lang(lang)
    return ReplyKeyboardMarkup(
        keyboard=[[_btn(t(lng, "common.cancel"))]],
        resize_keyboard=True,
    )


def skip_cancel_kb(lang) -> ReplyKeyboardMarkup:
    lng = normalize_lang(lang)
    return ReplyKeyboardMarkup(
        keyboard=[
            [_btn(t(lng, "common.skip"))],
            [_btn(t(lng, "common.cancel"))],
        ],
        resize_keyboard=True,
    )
