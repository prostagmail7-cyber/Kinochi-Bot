"""Owner home, analytics, logs and system diagnostics."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.queries import sponsors as sponsors_q
from bot.database.queries import stats as stats_q
from bot.filters.access import IsOwner
from bot.handlers.common import safe_edit_text
from bot.keyboards.main import BTN_OWNER
from bot.keyboards.owner import owner_panel_keyboard
from bot.services.media import validate_db_channel
from bot.utils.formatting import stats_text

router = Router(name="owner-panel")
router.message.filter(IsOwner())
router.callback_query.filter(IsOwner())

PANEL = (
    "<b>👑 Egasi paneli</b>\n\n"
    "Homiylar, post kanallari, adminlar, VIP, statistika, "
    "qaydlar va xabar tarqatishni to‘liq boshqarish."
)


@router.message(Command("owner"))
@router.message(F.text == BTN_OWNER)
async def cmd_owner(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(PANEL, reply_markup=owner_panel_keyboard())


@router.callback_query(F.data == "owner:home")
async def owner_home(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer()
    await safe_edit_text(callback, PANEL, owner_panel_keyboard())


@router.message(Command("cancel"), StateFilter("*"))
async def owner_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("❌ Bekor qilindi.", reply_markup=owner_panel_keyboard())


@router.callback_query(F.data == "owner:cancel")
async def owner_cancel_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("Bekor qilindi.")
    await safe_edit_text(callback, PANEL, owner_panel_keyboard())


@router.callback_query(F.data == "owner:stats")
async def owner_stats(callback: CallbackQuery, session: AsyncSession) -> None:
    data = await stats_q.summary(session)
    await callback.answer()
    await safe_edit_text(
        callback,
        stats_text(data, owner=True),
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Yangilash", callback_data="owner:stats")],
                [InlineKeyboardButton(text="⬅️ Bot egasi paneli", callback_data="owner:home")],
            ]
        ),
    )


@router.callback_query(F.data == "owner:logs")
async def download_logs(callback: CallbackQuery) -> None:
    await callback.answer()
    if not settings.log_file.exists():
        await callback.bot.send_message(callback.from_user.id, "Qaydlar fayli topilmadi.")
        return
    await callback.bot.send_document(
        callback.from_user.id,
        FSInputFile(settings.log_file, filename="bot.log"),
        caption=(
            f"📄 <b>Joriy qaydlar</b>\n"
            f"{settings.log_file.name} · {settings.log_file.stat().st_size / 1024:.1f} KB"
        ),
    )


@router.callback_query(F.data == "owner:system")
async def system_status(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    status = await validate_db_channel(callback.bot)
    sponsors = await sponsors_q.list_all(session)
    posts = await sponsors_q.list_post_channels(session, active_only=False)
    from html import escape

    text = (
        "<b>⚙️ Tizim</b>\n\n"
        f"🤖 Bot: @{escape(getattr(callback.bot, 'username', 'noma’lum') or 'noma’lum')}\n"
        f"👑 Bot egasining ID si: <code>{settings.owner_id}</code>\n"
        f"🗄 Ma’lumotlar bazasi: {'SQLite' if settings.is_sqlite else 'PostgreSQL'}\n"
        f"🖥 Veb port: {settings.effective_web_port}\n"
        f"📦 Saqlash kanali: {escape(status)}\n"
        f"📢 Homiylar: {len(sponsors)} ({sum(1 for s in sponsors if s.is_active)} ta faol)\n"
        f"📣 Post kanallari: {len(posts)} ({sum(1 for p in posts if p.is_active)} ta faol)\n"
        f"⏱ Homiylarni tekshirish oralig‘i: {settings.sponsor_check_interval}s"
    )
    await callback.answer()
    await safe_edit_text(
        callback,
        text,
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Yangilash", callback_data="owner:system")],
                [InlineKeyboardButton(text="⬅️ Bot egasi paneli", callback_data="owner:home")],
            ]
        ),
    )
