"""Owner panel inline klaviaturalari."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.database.models import Admin, AdminRole, Channel, ChannelType, PromoCode
from bot.i18n import normalize_lang, t
from bot.keyboards.callbacks import ConfirmCB, OwnerCB
from bot.utils.formatting import fmt_price

SETTING_KEYS = [
    "force_subscribe_enabled",
    "search_enabled",
    "premium_enabled",
    "daily_bonus_enabled",
    "auto_post_enabled",
]

TEXT_SETTING_KEYS = {
    "welcome_text_uz": "owner.set_welcome_uz",
    "welcome_text_ru": "owner.set_welcome_ru",
    "force_subscribe_text_uz": "owner.set_force_uz",
    "force_subscribe_text_ru": "owner.set_force_ru",
    "support_username": "owner.set_support",
}

PRICE_KEYS = {
    "price_1m": "owner.price_1m_label",
    "price_3m": "owner.price_3m_label",
    "default_movie_price": "owner.price_movie_label",
    "stars_price_1m": "owner.price_stars_1m_label",
    "stars_price_3m": "owner.price_stars_3m_label",
    "stars_price_movie": "owner.price_stars_movie_label",
}

_STARS_KEYS = {"stars_price_1m", "stars_price_3m", "stars_price_movie"}


def _back_button(lang) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=t(lang, "common.back"),
        callback_data=OwnerCB(action="panel").pack(),
    )


def owner_cancel_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.cancel"),
                    callback_data=OwnerCB(action="cancel").pack(),
                )
            ]
        ]
    )


def owner_back_kb(lang) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_back_button(lang)]])


def admins_list_kb(admins: list[Admin], lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for admin in admins:
        user = admin.user
        name = user.full_name or str(user.tg_id)
        icon = "👑" if admin.role == AdminRole.OWNER else "🛡"
        builder.row(
            InlineKeyboardButton(
                text=f"{icon} {name} ({user.tg_id})"[:64],
                callback_data=OwnerCB(action="adm_info", item_id=admin.id).pack(),
            )
        )
        if admin.role != AdminRole.OWNER:
            builder.row(
                InlineKeyboardButton(
                    text=t(lng, "owner.delete_button"),
                    callback_data=OwnerCB(action="adm_del", item_id=admin.id).pack(),
                )
            )
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "owner.add_admin"),
            callback_data=OwnerCB(action="adm_add").pack(),
        )
    )
    builder.row(_back_button(lng))
    return builder.as_markup()


def admin_confirm_kb(admin: Admin, lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.yes"),
                    callback_data=ConfirmCB(
                        action="owner_adm_del", item_id=admin.id
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "common.no"),
                    callback_data=OwnerCB(action="admins").pack(),
                ),
            ]
        ]
    )


def channels_list_kb(
    channels: list[Channel], lang, *, ch_type: ChannelType
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for channel in channels:
        status = "🟢" if channel.is_active else "🔴"
        title = channel.title or str(channel.chat_id)
        builder.row(
            InlineKeyboardButton(
                text=f"{status} {title}"[:64],
                callback_data=OwnerCB(action="ch_toggle", item_id=channel.id).pack(),
            ),
            InlineKeyboardButton(
                text="🗑",
                callback_data=OwnerCB(action="ch_del", item_id=channel.id).pack(),
            ),
        )
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "owner.channel_add"),
            callback_data=OwnerCB(action=f"ch_add_{ch_type.value}").pack(),
        )
    )
    builder.row(_back_button(lng))
    return builder.as_markup()


def channel_confirm_kb(channel: Channel, lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    cancel_action = "force" if channel.type == ChannelType.FORCE else "post"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.yes"),
                    callback_data=ConfirmCB(
                        action="owner_ch_del", item_id=channel.id
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "common.no"),
                    callback_data=OwnerCB(action=cancel_action).pack(),
                ),
            ]
        ]
    )


def pricing_kb(prices, lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    values = {
        "price_1m": prices.price_1m,
        "price_3m": prices.price_3m,
        "default_movie_price": prices.movie_price,
        "stars_price_1m": prices.stars_1m,
        "stars_price_3m": prices.stars_3m,
        "stars_price_movie": prices.stars_movie,
    }
    builder = InlineKeyboardBuilder()
    for key, label_key in PRICE_KEYS.items():
        value = values[key]
        shown = str(value) if key in _STARS_KEYS else fmt_price(int(value))
        builder.row(
            InlineKeyboardButton(
                text=f"{t(lng, label_key)}: {shown}"[:64],
                callback_data=OwnerCB(action=f"price_{key}").pack(),
            )
        )
    builder.row(_back_button(lng))
    return builder.as_markup()


def promos_list_kb(promos: list[PromoCode], lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for promo in promos:
        status = "🟢" if promo.is_active else "🔴"
        limit = "∞" if promo.max_uses == 0 else str(promo.max_uses)
        builder.row(
            InlineKeyboardButton(
                text=f"{status} {promo.code} · +{promo.days}d · {promo.uses}/{limit}"[:64],
                callback_data=OwnerCB(action="promo_toggle", item_id=promo.id).pack(),
            ),
            InlineKeyboardButton(
                text="🗑",
                callback_data=OwnerCB(action="promo_del", item_id=promo.id).pack(),
            ),
        )
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "owner.promo_add"),
            callback_data=OwnerCB(action="promo_add").pack(),
        )
    )
    builder.row(_back_button(lng))
    return builder.as_markup()


def promo_confirm_kb(promo: PromoCode, lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.yes"),
                    callback_data=ConfirmCB(
                        action="owner_promo_del", item_id=promo.id
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "common.no"),
                    callback_data=OwnerCB(action="promo").pack(),
                ),
            ]
        ]
    )


def settings_kb(values: dict[str, str], lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    labels = {
        "force_subscribe_enabled": t(lng, "owner.toggle_force"),
        "search_enabled": t(lng, "owner.toggle_search"),
        "premium_enabled": t(lng, "owner.toggle_premium"),
        "daily_bonus_enabled": t(lng, "owner.toggle_bonus"),
        "auto_post_enabled": t(lng, "owner.toggle_autopost"),
    }
    builder = InlineKeyboardBuilder()
    for key in SETTING_KEYS:
        enabled = values.get(key, "false").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        mark = "🟢" if enabled else "🔴"
        label = labels.get(key, key)
        builder.row(
            InlineKeyboardButton(
                text=f"{mark} {label}"[:64],
                callback_data=OwnerCB(action=f"toggle_{key}").pack(),
            )
        )
    for key, label_key in TEXT_SETTING_KEYS.items():
        builder.row(
            InlineKeyboardButton(
                text=f"✏️ {t(lng, label_key)}"[:64],
                callback_data=OwnerCB(action=f"settext_{key}").pack(),
            )
        )
    builder.row(_back_button(lng))
    return builder.as_markup()
