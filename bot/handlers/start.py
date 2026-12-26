"""Start, help, deep links, cancellation and subscription re-check."""

from __future__ import annotations

import logging

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import User
from bot.database.queries import movies as movies_q
from bot.handlers.common import (
    edit_home,
    require_subscription,
    send_home,
    send_movie_card,
    send_subscription_prompt,
)
from bot.services.subscription import subscription_service

logger = logging.getLogger(__name__)
router = Router(name="start")

HELP_TEXT = (
    "<b>ℹ️ Yordam</b>\n\n"
    "<b>Foydalanuvchi buyruqlari</b>\n"
    "/start — bosh menyu\n"
    "/search &lt;nomi yoki kodi&gt; — katalogdan qidirish\n"
    "/top — eng yuqori reytingli kinolar\n"
    "/random — tasodifiy kino\n"
    "/saved — sevimlilar\n"
    "/history — tomosha tarixi\n"
    "/settings — menyu va VIP sozlamalari\n"
    "/id — Telegram ID raqamingiz\n\n"
    "<b>Chatlarda ulashish</b>\n"
    "Kino ulashish uchun istalgan chatda <code>@this_bot kino nomi</code> deb yozing.\n\n"
    "<b>Admin</b>\n"
    "/admin — kino va qismlarni boshqarish\n"
    "/addepisode &lt;kod&gt; [fasl] [480|720|1080] — keyingi qismni qo‘shish uchun videoga javob bering\n\n"
    "<b>Bot egasi</b>\n"
    "/owner — kanallar, adminlar, VIP, statistika, qaydlar va xabar tarqatish"
)


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    session: AsyncSession,
    user: User,
    state: FSMContext,
    is_admin: bool = False,
    is_owner: bool = False,
) -> None:
    await state.clear()

    if not is_admin:
        missing = await require_subscription(message.bot, session, user)
        if missing:
            await send_subscription_prompt(message.bot, message.chat.id, missing)
            return

    payload = ""
    if message.text and " " in message.text:
        payload = message.text.split(maxsplit=1)[1].strip()

    if payload.startswith("movie_"):
        try:
            movie_id = int(payload.removeprefix("movie_"))
        except ValueError:
            movie_id = 0
        movie = await movies_q.get_detail(session, movie_id) if movie_id else None
        if movie is not None and movie.is_active:
            await send_movie_card(
                message.bot,
                session,
                user,
                movie,
                chat_id=message.chat.id,
                is_admin=is_admin,
            )
            return
        await message.answer("Bu kino topilmadi. U o‘chirilgan bo‘lishi mumkin.")

    await send_home(
        message.bot,
        user,
        chat_id=message.chat.id,
        is_admin=is_admin,
        is_owner=is_owner,
    )


@router.message(Command("menu", "home"))
async def cmd_menu(
    message: Message,
    user: User,
    is_admin: bool = False,
    is_owner: bool = False,
) -> None:
    await send_home(
        message.bot,
        user,
        chat_id=message.chat.id,
        is_admin=is_admin,
        is_owner=is_owner,
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("id"))
async def cmd_id(message: Message, user: User) -> None:
    await message.answer(
        f"<b>Telegram ID raqamingiz:</b> <code>{user.id}</code>\n"
        f"<b>Chat ID raqami:</b> <code>{message.chat.id}</code>"
    )


@router.message(Command("cancel"))
async def cmd_cancel(
    message: Message,
    state: FSMContext,
    user: User,
    is_admin: bool = False,
    is_owner: bool = False,
) -> None:
    await state.clear()
    await message.answer("❌ Bekor qilindi.")
    await send_home(
        message.bot,
        user,
        chat_id=message.chat.id,
        is_admin=is_admin,
        is_owner=is_owner,
    )


@router.callback_query(lambda call: call.data == "sub:check")
async def check_subscription(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    is_admin: bool = False,
    is_owner: bool = False,
) -> None:
    subscription_service.invalidate_user(user.id)
    missing = await subscription_service.missing_sponsors(
        callback.bot, session, user.id, use_cache=False
    )
    if missing:
        names = "\n".join(f"• {sponsor.title or sponsor.chat_id}" for sponsor in missing)
        await callback.answer(f"Hali a’zo emassiz:\n{names}", show_alert=True)
        return

    await callback.answer("✅ Obuna tasdiqlandi. Xush kelibsiz!")
    if callback.message is not None:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:  # noqa: BLE001
            pass

    if user.ui_mode == "reply":
        await send_home(
            callback.bot,
            user,
            chat_id=user.id,
            is_admin=is_admin,
            is_owner=is_owner,
        )
    else:
        await edit_home(
            callback, user, is_admin=is_admin, is_owner=is_owner
        )
