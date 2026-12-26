"""Owner-controlled admin RBAC."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.queries import admins as admins_q
from bot.filters.access import IsOwner
from bot.handlers.common import safe_edit_text
from bot.keyboards.owner import admins_keyboard
from bot.states.owner import AddAdmin
from bot.utils.formatting import format_dt

router = Router(name="owner-admins")
router.message.filter(IsOwner())
router.callback_query.filter(IsOwner())


async def _admins_text(session: AsyncSession) -> str:
    admins = await admins_q.list_all(session)
    lines = [
        "<b>👮 Adminlar</b>",
        "",
        f"👑 Bot egasi: <code>{settings.owner_id}</code>",
        "",
    ]
    if not admins:
        lines.append("Tayinlangan adminlar yo‘q.")
    else:
        for admin in admins:
            lines.append(
                f"👤 <code>{admin.user_id}</code> · "
                f"{'faol' if admin.is_active else 'nofaol'} · "
                f"added {format_dt(admin.created_at)}"
            )
    lines.extend(
        [
            "",
            "Admins can manage movies, ta qism and post cards. "
            "Owner-only tools stay hidden.",
        ]
    )
    return "\n".join(lines)


async def _render(callback: CallbackQuery, session: AsyncSession) -> None:
    admins = await admins_q.list_all(session)
    await safe_edit_text(callback, await _admins_text(session), admins_keyboard(admins))


@router.callback_query(F.data == "owner:admins")
async def admins_panel(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    await _render(callback, session)


@router.callback_query(F.data == "owner:admin:add")
async def admin_add_entry(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddAdmin.user_id)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>➕ Admin qo‘shishistrator</b>\n\nTelegram foydalanuvchisining ID raqamini yuboring.\n"
        "Shundan keyin foydalanuvchi /admin panelini ochishi mumkin.",
    )


@router.message(AddAdmin.user_id, F.text)
async def admin_add(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("Telegram foydalanuvchisining raqamli ID sini yuboring.")
        return
    user_id = int(raw)
    if user_id == settings.owner_id:
        await message.answer("Bu bot egasining akkaunti.")
        return
    await admins_q.add(session, user_id, added_by=message.from_user.id)
    await state.clear()
    await message.answer(f"✅ <code>{user_id}</code> endi admin.")
    await _render_message(message, session)


async def _render_message(message: Message, session: AsyncSession) -> None:
    admins = await admins_q.list_all(session)
    await message.answer(await _admins_text(session), reply_markup=admins_keyboard(admins))


@router.callback_query(F.data.startswith("owner:admin:del:"))
async def admin_remove(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        user_id = int(callback.data.split(":")[3])
    except (ValueError, IndexError):
        await callback.answer("Admin noto‘g‘ri.", show_alert=True)
        return
    if user_id == settings.owner_id:
        await callback.answer("Bot egasini olib tashlab bo‘lmaydi.", show_alert=True)
        return
    removed = await admins_q.remove(session, user_id)
    await callback.answer("Admin olib tashlandi." if removed else "Admin topilmadi.")
    await _render(callback, session)
