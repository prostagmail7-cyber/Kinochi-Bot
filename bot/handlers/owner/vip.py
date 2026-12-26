"""Owner VIP configuration and manual ta a’zohip management."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.base import utcnow
from bot.database.models import User
from bot.database.queries import settings as settings_q
from bot.database.queries import users as users_q
from bot.filters.access import IsOwner
from bot.handlers.common import safe_edit_text
from bot.keyboards.owner import vip_keyboard
from bot.states.owner import VipSetting
from bot.utils.formatting import format_dt

router = Router(name="owner-vip")
router.message.filter(IsOwner())
router.callback_query.filter(IsOwner())


async def _vip_text(session: AsyncSession) -> str:
    enabled = await settings_q.get_bool(session, "vip_enabled", True)
    price = await settings_q.get_value(session, "vip_price", settings.vip_price)
    if price == "Contact support for details":
        price = "Batafsil ma’lumot uchun adminga murojaat qiling"
    contact = await settings_q.get_value(session, "vip_contact", settings.contact)
    active = int(
        (
            await session.scalar(
                select(func.count(User.id)).where(
                    User.is_premium.is_(True),
                    or_(User.premium_until.is_(None), User.premium_until > utcnow()),
                )
            )
        )
        or 0
    )
    return (
        "<b>⭐ VIP sozlamalari</b>\n\n"
        f"Tizim: <b>{'yoqilgan' if enabled else 'o‘chirilgan'}</b>\n"
        f"Faol VIP foydalanuvchilar: <b>{active:,}</b>\n\n"
        f"Narx matni: {escape(price or '—')}\n"
        f"Aloqa: {escape(contact or '—')}\n\n"
        "VIP kinolar 🔒 bilan belgilangan. Quyidan VIP huquqini bering. "
        "VIP xizmatini qo‘lda yoqish mumkin."
    )


async def _render(callback: CallbackQuery, session: AsyncSession) -> None:
    enabled = await settings_q.get_bool(session, "vip_enabled", True)
    await safe_edit_text(callback, await _vip_text(session), vip_keyboard(enabled))


async def _send(message: Message, session: AsyncSession) -> None:
    enabled = await settings_q.get_bool(session, "vip_enabled", True)
    await message.answer(await _vip_text(session), reply_markup=vip_keyboard(enabled))


@router.callback_query(F.data == "owner:vip")
async def vip_panel(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext
) -> None:
    await state.clear()
    await callback.answer()
    await _render(callback, session)


@router.callback_query(F.data == "owner:vip:toggle")
async def toggle_vip_system(callback: CallbackQuery, session: AsyncSession) -> None:
    enabled = await settings_q.get_bool(session, "vip_enabled", True)
    await settings_q.set_value(session, "vip_enabled", "0" if enabled else "1")
    await callback.answer("VIP tizimi o‘chirildi." if enabled else "VIP tizimi yoqildi.")
    await _render(callback, session)


@router.callback_query(F.data == "owner:vip:price")
async def set_price_entry(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await state.set_state(VipSetting.price)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>💰 VIP narxi matni</b>\n\n"
        "Foydalanuvchilarga ko‘rsatiladigan matnni yuboring (masalan, "
        "<code>30 kun — 50 000 so‘m</code>).",
        _cancel(),
    )


@router.callback_query(F.data == "owner:vip:contact")
async def set_contact_entry(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(VipSetting.contact)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>📞 VIP uchun aloqa</b>\n\nAloqa ma’lumotini yuboring yoki tozalash uchun /skip buyrug‘ini kiriting.",
        _cancel(),
    )


@router.callback_query(F.data == "owner:vip:grant")
async def grant_entry(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(VipSetting.grant)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>⭐ VIP berish / uzaytirish</b>\n\n"
        "<code>user_id days</code> shaklida yuboring.\n"
        "Masalan: <code>123456789 30</code>\n\n"
        "Kunlar qolgan VIP muddatiga qo‘shiladi.",
        _cancel(),
    )


@router.callback_query(F.data == "owner:vip:revoke")
async def revoke_entry(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(VipSetting.revoke)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>🚫 VIPni bekor qilish</b>\n\nVIPni darhol bekor qilish uchun foydalanuvchi ID sini yuboring.",
        _cancel(),
    )


def _cancel() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="owner:vip")]
        ]
    )


@router.message(VipSetting.price, F.text)
async def save_price(message: Message, state: FSMContext, session: AsyncSession) -> None:
    value = (message.text or "").strip()[:255]
    if not value:
        await message.answer("Narx matnini yuboring yoki /cancel buyrug‘ini kiriting.")
        return
    await settings_q.set_value(session, "vip_price", value)
    await state.clear()
    await message.answer("✅ VIP narxi matni yangilandi.")
    await _send(message, session)


@router.message(VipSetting.contact, F.text)
async def save_contact(message: Message, state: FSMContext, session: AsyncSession) -> None:
    raw = (message.text or "").strip()
    value = "" if raw.lower() in {"/skip", "skip", "-", "none"} else raw[:255]
    await settings_q.set_value(session, "vip_contact", value)
    await state.clear()
    await message.answer("✅ VIP uchun aloqa yangilandi." if value else "✅ VIP uchun aloqa tozalandi.")
    await _send(message, session)


@router.message(VipSetting.grant, F.text)
async def grant_vip(message: Message, state: FSMContext, session: AsyncSession) -> None:
    parts = (message.text or "").split()
    if not parts or not parts[0].isdigit():
        await message.answer("<code>user_id days</code> shaklida yuboring, masalan: <code>123456789 30</code>.")
        return
    user_id = int(parts[0])
    days = 30
    if len(parts) >= 2:
        if not parts[1].isdigit():
            await message.answer("Kunlar soni musbat bo‘lishi kerak.")
            return
        days = max(1, min(int(parts[1]), 3650))

    user = await users_q.get(session, user_id)
    if user is None:
        await message.answer(
            "Foydalanuvchi hali botni ishga tushirmagan. Avval /start yuborishini so‘rang."
        )
        return

    until = await users_q.grant_premium(session, user, days)
    await state.clear()
    await message.answer(
        f"⭐ VIP berildi: <code>{user_id}</code> <b>{days}</b> kun.\n"
        f"Amal qilish muddati: <b>{format_dt(until)}</b>."
    )
    await _send(message, session)


@router.message(VipSetting.revoke, F.text)
async def revoke_vip(message: Message, state: FSMContext, session: AsyncSession) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("Foydalanuvchining raqamli ID sini yuboring.")
        return
    user = await users_q.get(session, int(raw))
    if user is None:
        await message.answer("Foydalanuvchi topilmadi. U avval botni ishga tushirishi kerak.")
        return
    await users_q.revoke_premium(session, user)
    await state.clear()
    await message.answer(f"🚫 VIP bekor qilindi: <code>{user.id}</code>.")
    await _send(message, session)
