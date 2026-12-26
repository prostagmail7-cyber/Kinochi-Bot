"""Asosiy menyu handlerlari va umumiy navigatsiya."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.models import User
from bot.database.queries import genres as genres_q
from bot.handlers.common import render_section, safe_edit, send_welcome
from bot.i18n import t
from bot.keyboards.callbacks import GenreCB, MenuCB, NoopCB, PageCB
from bot.keyboards.inline import genres_kb, language_kb
from bot.utils.formatting import profile_text
from bot.utils.menu_texts import common_texts, menu_texts

router = Router(name="menu")


# ------------------------------------------------------------------
#  Yordamchi
# ------------------------------------------------------------------
async def _send_section(
    message: Message,
    session: AsyncSession,
    user: User,
    lang,
    section: str,
    extra: str = "",
) -> None:
    result = await render_section(session, lang, section, 1, extra, user.id)
    if result is None:
        await message.answer(t(lang, "common.not_found"))
        return
    text, keyboard = result
    await message.answer(text, reply_markup=keyboard)


# ------------------------------------------------------------------
#  Reply tugmalari
# ------------------------------------------------------------------
@router.message(StateFilter(None), F.text.in_(menu_texts("movies")))
async def btn_movies(message: Message, session: AsyncSession, user: User, lang) -> None:
    await _send_section(message, session, user, lang, "movies")


@router.message(StateFilter(None), F.text.in_(menu_texts("top")))
async def btn_top(message: Message, session: AsyncSession, user: User, lang) -> None:
    await _send_section(message, session, user, lang, "top")


@router.message(StateFilter(None), F.text.in_(menu_texts("serials")))
async def btn_serials(message: Message, session: AsyncSession, user: User, lang) -> None:
    await _send_section(message, session, user, lang, "serials")


@router.message(StateFilter(None), F.text.in_(menu_texts("favorites")))
async def btn_favorites(message: Message, session: AsyncSession, user: User, lang) -> None:
    await _send_section(message, session, user, lang, "favorites")


@router.message(StateFilter(None), F.text.in_(menu_texts("genres")))
async def btn_genres(message: Message, session: AsyncSession, lang) -> None:
    genres = await genres_q.list_genres(session)
    if not genres:
        await message.answer(t(lang, "common.not_found"))
        return
    await message.answer(
        t(lang, "common.choose"),
        reply_markup=genres_kb(genres, lang),
    )


@router.message(StateFilter(None), F.text.in_(menu_texts("profile")))
async def btn_profile(message: Message, lang, user: User) -> None:
    await message.answer(profile_text(user, lang))


@router.message(StateFilter(None), F.text.in_(menu_texts("premium")))
async def btn_premium(message: Message, lang) -> None:
    # Asosiy ishlov premium routerda; bu faqat zaxira
    await message.answer(t(lang, "premium.title"))


@router.message(StateFilter(None), F.text.in_(menu_texts("support")))
async def btn_support(
    message: Message, session: AsyncSession, lang
) -> None:
    from bot.database.queries import settings as settings_q

    support = await settings_q.get_setting(
        session, "support_username", settings.support_username
    )
    support = support or settings.support_username
    if lang and getattr(lang, "value", "uz") == "ru":
        text = f"💬 По вопросам обращайтесь: {support}"
    else:
        text = f"💬 Savollar bo'lsa murojaat qiling: {support}"
    await message.answer(text)


@router.message(StateFilter(None), F.text.in_(menu_texts("language")))
async def btn_language(message: Message, lang) -> None:
    await message.answer(
        t(lang, "start.choose_language"),
        reply_markup=language_kb(),
    )


@router.message(StateFilter(None), F.text.in_(common_texts("main_menu")))
async def btn_main_menu(
    message: Message,
    session: AsyncSession,
    user: User,
    lang,
    bot_username: str = "",
) -> None:
    await send_welcome(message, session, user, lang, bot_username)


# ------------------------------------------------------------------
#  Callbacklar
# ------------------------------------------------------------------
@router.callback_query(GenreCB.filter())
async def genre_selected(
    callback: CallbackQuery,
    callback_data: GenreCB,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    result = await render_section(
        session, lang, "genre", 1, str(callback_data.genre_id), user.id
    )
    if result is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    text, keyboard = result
    await safe_edit(callback, text, keyboard)
    await callback.answer()


@router.callback_query(PageCB.filter())
async def page_navigation(
    callback: CallbackQuery,
    callback_data: PageCB,
    session: AsyncSession,
    user: User,
    lang,
    state: FSMContext,
) -> None:
    section = callback_data.section
    extra = callback_data.extra

    if section == "search":
        data = await state.get_data()
        extra = data.get("search_query", "")
        if not extra:
            await callback.answer(t(lang, "search.enter_title"), show_alert=True)
            return

    result = await render_section(
        session, lang, section, callback_data.page, extra, user.id
    )
    if result is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    text, keyboard = result
    await safe_edit(callback, text, keyboard)
    await callback.answer()


@router.callback_query(MenuCB.filter())
async def menu_callback(
    callback: CallbackQuery,
    callback_data: MenuCB,
    session: AsyncSession,
    user: User,
    lang,
    state: FSMContext,
    bot_username: str = "",
) -> None:
    action = callback_data.action
    if action == "main":
        await state.clear()
        await callback.answer()
        await safe_edit(callback, t(lang, "start.menu_title"))
    elif action == "search":
        await callback.answer()
    else:
        await callback.answer()


@router.callback_query(NoopCB.filter())
async def noop_callback(callback: CallbackQuery, lang) -> None:
    await callback.answer()
