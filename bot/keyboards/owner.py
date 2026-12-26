"""Bot egasi paneli keyboards."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.database.models import Admin, PostChannel, SponsorChannel


def owner_panel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Statistika", callback_data="owner:stats"),
                InlineKeyboardButton(text="📢 Homiylar", callback_data="owner:sponsors"),
            ],
            [
                InlineKeyboardButton(text="📣 Post kanallari", callback_data="owner:posts"),
                InlineKeyboardButton(text="👮 Adminlar", callback_data="owner:admins"),
            ],
            [
                InlineKeyboardButton(text="⭐ VIP sozlamalari", callback_data="owner:vip"),
                InlineKeyboardButton(text="📨 Xabar tarqatish", callback_data="owner:broadcast"),
            ],
            [
                InlineKeyboardButton(text="📄 Qaydlarni yuklab olish", callback_data="owner:logs"),
                InlineKeyboardButton(text="⚙️ Tizim", callback_data="owner:system"),
            ],
            [
                InlineKeyboardButton(text="🛠 Admin paneli", callback_data="admin:home"),
                InlineKeyboardButton(text="🏠 Foydalanuvchi menyusi", callback_data="menu:home"),
            ],
        ]
    )


def sponsor_list_keyboard(sponsors: list[SponsorChannel]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for sponsor in sponsors:
        icon = "🟢" if sponsor.is_active else "🔴"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{icon} {sponsor.title or sponsor.chat_id}"[:55],
                    callback_data=f"owner:sp:toggle:{sponsor.id}",
                ),
                InlineKeyboardButton(
                    text="🗑", callback_data=f"owner:sp:del:{sponsor.id}"
                ),
            ]
        )
    rows.append([InlineKeyboardButton(text="➕ Homiy qo‘shish", callback_data="owner:sp:add")])
    rows.append([InlineKeyboardButton(text="⬅️ Bot egasi paneli", callback_data="owner:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def post_channels_keyboard(channels: list[PostChannel]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for channel in channels:
        icon = "🟢" if channel.is_active else "🔴"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{icon} {channel.title or channel.chat_id}"[:55],
                    callback_data=f"owner:post:toggle:{channel.id}",
                ),
                InlineKeyboardButton(
                    text="🗑", callback_data=f"owner:post:del:{channel.id}"
                ),
            ]
        )
    rows.append([InlineKeyboardButton(text="➕ Post kanali qo‘shish", callback_data="owner:post:add")])
    rows.append([InlineKeyboardButton(text="⬅️ Bot egasi paneli", callback_data="owner:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admins_keyboard(admins: list[Admin]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for admin in admins:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"👤 {admin.user_id}", callback_data=f"owner:admin:del:{admin.user_id}"
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="➕ Admin qo‘shish", callback_data="owner:admin:add")])
    rows.append([InlineKeyboardButton(text="⬅️ Bot egasi paneli", callback_data="owner:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def vip_keyboard(enabled: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"VIP tizimi: {'YOQILGAN' if enabled else 'O‘CHIRILGAN'}",
                    callback_data="owner:vip:toggle",
                )
            ],
            [
                InlineKeyboardButton(text="Narx matnini belgilash", callback_data="owner:vip:price"),
                InlineKeyboardButton(text="Aloqa ma’lumotini belgilash", callback_data="owner:vip:contact"),
            ],
            [
                InlineKeyboardButton(text="VIP berish / uzaytirish", callback_data="owner:vip:grant"),
                InlineKeyboardButton(text="VIPni bekor qilish", callback_data="owner:vip:revoke"),
            ],
            [
                InlineKeyboardButton(text="🔄 Yangilash", callback_data="owner:vip"),
                InlineKeyboardButton(text="⬅️ Bot egasi paneli", callback_data="owner:home"),
            ],
        ]
    )


def broadcast_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🚀 Xabar tarqatishni boshlash", callback_data="owner:broadcast:start")],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="owner:broadcast:cancel")],
        ]
    )
