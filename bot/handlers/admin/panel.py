"""Admin home, statistics, movie list and lookup."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.queries import movies as movies_q
from bot.database.queries import stats as stats_q
from bot.filters.access import IsAdmin
from bot.handlers.admin.common import send_admin_movie
from bot.handlers.common import safe_edit_text
from bot.keyboards.admin import admin_panel_keyboard
from bot.keyboards.main import BTN_ADMIN
from bot.states.admin import FindMovie
from bot.utils.formatting import movie_short_line, stats_text
from bot.utils.pagination import page_info

router = Router(name="admin-panel")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

PANEL_TEXT = (
    "<b>🛠 Admin paneli</b>\n\n"
    "Katalogni boshqaring, qismlarni yuklang va kino ma’lumotlarini "
    "ochiq kanallaringizga joylang."
)


@router.message(Command("admin"))
@router.message(F.text == BTN_ADMIN)
async def cmd_admin(
    message: Message,
    state: FSMContext,
    is_owner: bool = False,
) -> None:
    await state.clear()
    await message.answer(PANEL_TEXT, reply_markup=admin_panel_keyboard(is_owner))


@router.callback_query(F.data == "admin:home")
async def admin_home(
    callback: CallbackQuery,
    state: FSMContext,
    is_owner: bool = False,
) -> None:
    await state.clear()
    await callback.answer()
    await safe_edit_text(callback, PANEL_TEXT, admin_panel_keyboard(is_owner))


@router.message(Command("cancel"), StateFilter("*"))
async def cancel_state(message: Message, state: FSMContext, is_owner: bool = False) -> None:
    await state.clear()
    await message.answer("❌ Bekor qilindi.", reply_markup=admin_panel_keyboard(is_owner))


@router.callback_query(F.data == "adm:cancel")
async def cancel_callback(
    callback: CallbackQuery,
    state: FSMContext,
    is_owner: bool = False,
) -> None:
    await state.clear()
    await callback.answer("Bekor qilindi.")
    await safe_edit_text(callback, PANEL_TEXT, admin_panel_keyboard(is_owner))


@router.callback_query(F.data == "admin:stats")
async def admin_stats(
    callback: CallbackQuery,
    session: AsyncSession,
    is_owner: bool = False,
) -> None:
    data = await stats_q.summary(session)
    await callback.answer()
    await safe_edit_text(
        callback,
        stats_text(data, owner=is_owner),
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Yangilash", callback_data="admin:stats")],
                [InlineKeyboardButton(text="⬅️ Admin paneli", callback_data="admin:home")],
            ]
        ),
    )


@router.callback_query(F.data.startswith("admin:movies:"))
async def admin_movies(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    try:
        page = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        page = 0
    rows, total = await movies_q.admin_list(session, page=max(0, page))
    safe_page, pages = page_info(page, 10, total)
    if not rows and total and safe_page != max(0, page):
        rows, total = await movies_q.admin_list(session, page=safe_page)
    if not rows:
        await callback.answer("Hali kinolar yo‘q. Birinchi kinoni qo‘shing!", show_alert=True)
        return

    lines = []
    keyboard: list[list[InlineKeyboardButton]] = []
    for movie in rows:
        status = "" if movie.is_active else " · 🔴 yashirilgan"
        lines.append(movie_short_line(movie) + status)
        keyboard.append(
            [
                InlineKeyboardButton(
                    text=f"#{movie.id} {movie.title}"[:60],
                    callback_data=f"adm:movie:{movie.id}",
                )
            ]
        )
    nav = []
    if safe_page > 0:
        nav.append(
            InlineKeyboardButton(
                text="⬅️ Oldingi", callback_data=f"admin:movies:{safe_page - 1}"
            )
        )
    nav.append(InlineKeyboardButton(text=f"{safe_page + 1}/{pages}", callback_data="noop"))
    if safe_page + 1 < pages:
        nav.append(
            InlineKeyboardButton(
                text="Keyingi ➡️", callback_data=f"admin:movies:{safe_page + 1}"
            )
        )
    keyboard.append(nav)
    keyboard.append([InlineKeyboardButton(text="⬅️ Admin paneli", callback_data="admin:home")])
    await callback.answer()
    await safe_edit_text(
        callback,
        f"<b>🎬 Kinolar</b> · {total}\n\n" + "\n".join(lines),
        InlineKeyboardMarkup(inline_keyboard=keyboard),
    )


@router.callback_query(F.data == "admin:find")
async def find_movie(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(FindMovie.query)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>🔎 Kino qidirish</b>\n\nKino kodini yoki nomining bir qismini yuboring.",
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Bekor qilish", callback_data="admin:home")]
            ]
        ),
    )


@router.message(FindMovie.query, F.text)
async def find_movie_query(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    is_owner: bool = False,
) -> None:
    query = (message.text or "").strip()
    if not query:
        await message.answer("Kino kodi yoki nomini yuboring.")
        return
    await state.clear()

    if query.isdigit():
        movie = await movies_q.get_detail(session, int(query))
        if movie is not None:
            await send_admin_movie(
                message.bot,
                session,
                movie.id,
                message.chat.id,
                is_owner=is_owner,
            )
            return

    rows, total = await movies_q.search_text(session, query, page=0, per_page=10)
    if not rows:
        await message.answer("Mos kinolar topilmadi.")
        return
    keyboard = [
        [
            InlineKeyboardButton(
                text=f"#{movie.id} {movie.title}"[:60],
                callback_data=f"adm:movie:{movie.id}",
            )
        ]
        for movie in rows
    ]
    keyboard.append([InlineKeyboardButton(text="⬅️ Admin paneli", callback_data="admin:home")])
    await message.answer(
        f"<b>🔎 {total} ta natija</b>\n\n"
        + "\n".join(movie_short_line(movie) for movie in rows),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard),
    )


@router.callback_query(F.data.startswith("adm:movie:"))
async def admin_movie(
    callback: CallbackQuery, session: AsyncSession, is_owner: bool = False
) -> None:
    try:
        movie_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Kino kodi noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await callback.answer("Kino topilmadi.", show_alert=True)
        return
    from bot.handlers.admin.common import admin_movie_text
    from bot.keyboards.admin import admin_movie_keyboard

    await callback.answer()
    await safe_edit_text(
        callback,
        admin_movie_text(movie),
        admin_movie_keyboard(movie, is_owner=is_owner),
    )
