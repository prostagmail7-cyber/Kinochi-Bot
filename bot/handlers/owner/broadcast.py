"""Owner broadcast flow bilan: a preview and live progress."""

from __future__ import annotations

import asyncio
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.queries import users as users_q
from bot.filters.access import IsOwner
from bot.handlers.common import safe_edit_text
from bot.keyboards.owner import broadcast_confirm_keyboard, owner_panel_keyboard
from bot.services.broadcast import run_broadcast
from bot.states.owner import Broadcast

logger = logging.getLogger(__name__)
router = Router(name="owner-broadcast")
router.message.filter(IsOwner())
router.callback_query.filter(IsOwner())

_BACKGROUND: set[asyncio.Task] = set()


def _on_done(task: asyncio.Task) -> None:
    _BACKGROUND.discard(task)
    if task.cancelled():
        return
    error = task.exception()
    if error is not None:
        logger.error("Broadcast task failed: %r", error)


@router.callback_query(F.data == "owner:broadcast")
async def broadcast_entry(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(Broadcast.content)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>📨 Xabar tarqatish</b>\n\n"
        "Barcha faol foydalanuvchilarga yubormoqchi bo‘lgan xabaringizni yuboring.\n\n"
        "You can send text, a photo bilan: caption, a video, or any other "
        "single Telegram message. It is copied exactly as-is.",
    )


@router.message(Broadcast.content)
async def broadcast_content(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    recipients = await users_q.count_recipients(session)
    if recipients == 0:
        await state.clear()
        await message.answer(
            "Xabar yuborish uchun faol foydalanuvchilar yo‘q.", reply_markup=owner_panel_keyboard()
        )
        return

    await state.update_data(
        source_chat_id=message.chat.id,
        source_message_id=message.message_id,
        recipients=recipients,
    )
    await state.set_state(Broadcast.confirm)
    await message.answer(
        "<b>✅ Xabar tarqatishga tayyor</b>\n\n"
        f"Qabul qiluvchilar: <b>{recipients:,}</b>\n"
        "Yuborish tezligi: <b>soniyasiga 30 ta xabar</b>. Jarayon holati ko‘rsatiladi.\n\n"
        "Hozir boshlansinmi?",
        reply_markup=broadcast_confirm_keyboard(),
    )


@router.callback_query(F.data == "owner:broadcast:start")
async def start_broadcast(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
) -> None:
    data = await state.get_data()
    source_chat_id = data.get("source_chat_id")
    source_message_id = data.get("source_message_id")
    if not source_chat_id or not source_message_id:
        await callback.answer("Xabar ma’lumotlari eskirgan. Qaytadan boshlang.", show_alert=True)
        await state.clear()
        return

    recipients = await users_q.all_recipient_ids(session)
    if not recipients:
        await callback.answer("Faol qabul qiluvchilar yo‘q.", show_alert=True)
        await state.clear()
        return

    status = await callback.bot.send_message(
        callback.from_user.id, "⏳ Xabar tarqatishga tayyorlanmoqda…"
    )
    await callback.answer("Xabar tarqatish boshlandi.")
    await state.clear()
    await safe_edit_text(
        callback,
        "<b>📨 Xabar tarqatish</b>\n\nXabarlar yuborilmoqda. Jarayon haqidagi xabarni kuzating.",
        owner_panel_keyboard(),
    )

    task = asyncio.create_task(
        run_broadcast(
            callback.bot,
            owner_chat_id=callback.from_user.id,
            status_message_id=status.message_id,
            source_chat_id=int(source_chat_id),
            source_message_id=int(source_message_id),
            recipients=recipients,
            owner_id=callback.from_user.id,
        ),
        name="owner-broadcast",
    )
    _BACKGROUND.add(task)
    task.add_done_callback(_on_done)


@router.callback_query(F.data == "owner:broadcast:cancel")
async def cancel_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("Bekor qilindi.")
    await safe_edit_text(
        callback,
        "<b>👑 Egasi paneli</b>\n\nXabar tarqatish bekor qilindi.",
        owner_panel_keyboard(),
    )
