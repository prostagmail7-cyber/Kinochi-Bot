"""User settings: dynamic inline/reply menu and VIP information."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.models import User
from bot.database.queries import settings as settings_q
from bot.database.queries import users as users_q
from bot.handlers.common import send_home
from bot.keyboards.main import BTN_SETTINGS, remove_keyboard, settings_keyboard
from bot.utils.formatting import html, premium_text

router = Router(name="settings")


def settings_text(user: User) -> str:
    ui_label = "Xabar ichidagi menyu" if user.ui_mode == "inline" else "Pastki tugmalar"
    return (
        "<b>⚙️ Sozlamalar</b>\n\n"
        f"🖥 <b>Menyu turi:</b> {ui_label}\n"
        f"⭐ <b>Premium:</b> {premium_text(user)}\n\n"
        "Quyidagi variantlardan birini tanlang."
    )


async def _show_settings(callback: CallbackQuery, user: User) -> None:
    await callback.answer()
    from bot.handlers.common import safe_edit_text

    await safe_edit_text(callback, settings_text(user), settings_keyboard(user.ui_mode))


@router.message(Command("settings"))
@router.message(F.text == BTN_SETTINGS)
async def cmd_settings(message: Message, user: User) -> None:
    await message.answer(settings_text(user), reply_markup=settings_keyboard(user.ui_mode))


@router.callback_query(F.data == "settings:home")
async def settings_home(callback: CallbackQuery, user: User) -> None:
    await _show_settings(callback, user)


@router.callback_query(F.data == "settings:toggle_ui")
async def toggle_ui(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    is_admin: bool = False,
    is_owner: bool = False,
) -> None:
    mode = "reply" if user.ui_mode == "inline" else "inline"
    await users_q.set_ui_mode(session, user, mode)
    await callback.answer(
        "Pastki tugmalar yoqildi." if mode == "reply" else "Xabar ichidagi menyu yoqildi."
    )
    if mode == "reply":
        await send_home(
            callback.bot,
            user,
            chat_id=user.id,
            is_admin=is_admin,
            is_owner=is_owner,
        )
    else:
        await callback.bot.send_message(
            user.id,
            "✅ Pastki tugmalar olib tashlandi.",
            reply_markup=remove_keyboard(),
        )
        await send_home(
            callback.bot,
            user,
            chat_id=user.id,
            is_admin=is_admin,
            is_owner=is_owner,
        )


@router.callback_query(F.data == "settings:vip")
async def vip_info(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    enabled = await settings_q.get_bool(session, "vip_enabled", True)
    price = await settings_q.get_value(session, "vip_price", settings.vip_price)
    if price == "Contact support for details":
        price = "Batafsil ma’lumot uchun adminga murojaat qiling"
    contact = await settings_q.get_value(session, "vip_contact", settings.contact)
    text = (
        "<b>⭐ VIP / Premium</b>\n\n"
        f"Holati: <b>{premium_text(user)}</b>\n"
        f"VIP tizimi: {'yoqilgan' if enabled else 'o‘chirilgan'}\n\n"
        f"Narxi: {html(price) or 'adminga murojaat qiling'}\n"
        f"Aloqa: {html(contact) or 'ko‘rsatilmagan'}\n\n"
        "VIP kinolar 🔒 bilan belgilangan. VIP xizmatini yoqish yoki "
        "uzaytirish uchun adminga murojaat qiling."
    )
    await callback.answer()
    from bot.handlers.common import safe_edit_text

    await safe_edit_text(
        callback,
        text,
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="settings:home")]
            ]
        ),
    )
