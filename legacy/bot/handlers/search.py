"""Qidiruv handlerlari: nom / kod bo'yicha, tarix bilan."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import User
from bot.database.queries import history as history_q
from bot.handlers.common import render_section, safe_edit
from bot.i18n import t
from bot.keyboards.callbacks import HistoryCB
from bot.keyboards.inline import back_to_menu_kb, history_kb
from bot.utils.menu_texts import all_service_texts, menu_texts

router = Router(name="search")

MAX_QUERY_LEN = 100


async def _send_prompt(
    target: Message | CallbackQuery,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    items = await history_q.recent_items(session, user.id, limit=5)
    text = t(lang, "search.prompt")
    if items:
        text += "\n\n" + t(lang, "search.history_title")
        keyboard = history_kb([(item.id, item.query) for item in items], lang)
    else:
        keyboard = back_to_menu_kb(lang)

    if isinstance(target, CallbackQuery):
        await safe_edit(target, text, keyboard)
    else:
        await target.answer(text, reply_markup=keyboard)


@router.message(StateFilter(None), Command("search"))
async def cmd_search(message: Message, session: AsyncSession, user: User, lang) -> None:
    await _send_prompt(message, session, user, lang)


@router.message(StateFilter(None), F.text.in_(menu_texts("search")))
async def btn_search(message: Message, session: AsyncSession, user: User, lang) -> None:
    await _send_prompt(message, session, user, lang)


@router.callback_query(HistoryCB.filter())
async def history_callback(
    callback: CallbackQuery,
    callback_data: HistoryCB,
    session: AsyncSession,
    user: User,
    lang,
    state: FSMContext,
) -> None:
    if callback_data.action == "clear":
        await history_q.clear(session, user.id)
        await callback.answer(t(lang, "common.deleted"))
        await safe_edit(
            callback,
            t(lang, "search.prompt"),
            back_to_menu_kb(lang),
        )
        return

    try:
        item_id = int(callback_data.value)
    except (TypeError, ValueError):
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return

    item = await history_q.get_for_user(session, user.id, item_id)
    if item is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return

    query = item.query
    await state.update_data(search_query=query)
    result = await render_section(session, lang, "search", 1, query, user.id)
    if result is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    text, keyboard = result
    await safe_edit(callback, text, keyboard)
    await callback.answer()


@router.message(
    StateFilter(None),
    F.chat.type == "private",
    F.text,
    ~F.text.startswith("/"),
    ~F.text.in_(all_service_texts()),
)
async def do_search(
    message: Message,
    session: AsyncSession,
    user: User,
    lang,
    state: FSMContext,
) -> None:
    query = (message.text or "").strip()[:MAX_QUERY_LEN]
    if not query:
        return

    # Juda qisqa so'rovlar (kodlar bundan mustasno)
    if len(query) < 2 and not query.isdigit():
        await message.answer(t(lang, "search.enter_title"))
        return

    await history_q.add(session, user.id, query)
    await state.update_data(search_query=query)

    result = await render_section(session, lang, "search", 1, query, user.id)
    if result is None:
        await message.answer(t(lang, "search.no_results", query=query))
        return

    text, keyboard = result
    await message.answer(text, reply_markup=keyboard)
