"""Code/title fuzzy search and all catalogue browse modes."""

from __future__ import annotations

import logging
from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Movie, User
from bot.database.queries import movies as movies_q
from bot.handlers.common import safe_edit_text, send_movie_card
from bot.keyboards.main import (
    BTN_GENRES,
    BTN_RANDOM,
    BTN_SEARCH,
    BTN_TOP,
    REPLY_BUTTONS,
)
from bot.keyboards.movies import movie_list_keyboard
from bot.services.search_cache import SearchState, search_cache
from bot.states.user import SearchFlow
from bot.utils.formatting import movie_short_line, genre_text
from bot.utils.pagination import page_info

logger = logging.getLogger(__name__)
router = Router(name="search")

PER_PAGE = 8


def _no_results(text: str) -> tuple[str, InlineKeyboardMarkup]:
    return (
        text,
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔎 Yangi qidiruv", callback_data="menu:search")],
                [InlineKeyboardButton(text="🏠 Bosh menyu", callback_data="menu:home")],
            ]
        ),
    )


async def _fetch(
    session: AsyncSession, state: SearchState, page: int
) -> tuple[list[Movie], int, str]:
    if state.mode == "text":
        rows, total = await movies_q.search_text(session, state.query, page, PER_PAGE)
        if total == 0 and not state.query.isdigit():
            rows, total = await movies_q.fuzzy_search(
                session, state.query, page, PER_PAGE
            )
            if total:
                heading = f"🔎 O‘xshash natijalar: “{escape(state.query)}”"
            else:
                heading = f"🔎 Qidiruv natijalari: “{escape(state.query)}”"
        else:
            heading = f"🔎 Qidiruv natijalari: “{escape(state.query)}”"
    elif state.mode == "top":
        rows, total = await movies_q.browse(session, top=True, page=page, per_page=PER_PAGE)
        heading = "⭐ Eng yuqori reytingli"
    elif state.mode == "genre":
        rows, total = await movies_q.browse(
            session, genre_id=state.genre_id, page=page, per_page=PER_PAGE
        )
        heading = f"🎭 Janr: {escape(state.title)}"
    elif state.mode == "year":
        rows, total = await movies_q.browse(
            session, year=state.year, page=page, per_page=PER_PAGE
        )
        heading = f"📅 Yil: {state.year}"
    elif state.mode == "country":
        rows, total = await movies_q.browse(
            session, country=state.country, page=page, per_page=PER_PAGE
        )
        heading = f"🌍 Mamlakat: {escape(state.country or '')}"
    else:
        rows, total = [], 0
        heading = "🔎 Qidirish"
    return rows, total, heading


async def render_state(
    bot,
    session: AsyncSession,
    user: User,
    state: SearchState,
    page: int,
    *,
    chat_id: int | None = None,
    callback: CallbackQuery | None = None,
) -> None:
    search_cache.put(user.id, state)
    requested_page = max(0, page)
    rows, total, heading = await _fetch(session, state, requested_page)
    safe_page, pages = page_info(requested_page, PER_PAGE, total)
    if not rows and total and safe_page != requested_page:
        rows, total, heading = await _fetch(session, state, safe_page)

    if not rows:
        text, markup = _no_results(
            f"<b>{heading}</b>\n\nKino topilmadi. Boshqa nom, kod, janr, "
            "yil yoki mamlakatni sinab ko‘ring."
        )
    else:
        text = (
            f"<b>{heading}</b> · {total} ta natija\n"
            f"<i>Sahifa {safe_page + 1}/{pages}</i>\n\n"
            + "\n".join(movie_short_line(movie) for movie in rows)
        )
        markup = movie_list_keyboard(
            rows, page=safe_page, pages=pages, prefix="sres"
        )

    if callback is not None:
        await safe_edit_text(callback, text, markup)
    elif chat_id is not None:
        await bot.send_message(chat_id, text, reply_markup=markup)


async def _send_choice_list(
    callback: CallbackQuery,
    text: str,
    rows: list[list[InlineKeyboardButton]],
) -> None:
    rows.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="menu:home")])
    await safe_edit_text(callback, text, InlineKeyboardMarkup(inline_keyboard=rows))


async def _prompt_search(message: Message, state: FSMContext) -> None:
    await state.set_state(SearchFlow.waiting)
    await message.answer(
        "<b>🔎 Qidirish movies</b>\n\n"
        "Kino <b>nomini</b> yoki raqamli <b>kodini</b> yuboring.\n"
        "Misollar: <code>Inception</code>, <code>42</code>"
    )


async def _run_text_search(
    message: Message,
    session: AsyncSession,
    user: User,
    query: str,
    *,
    is_admin: bool = False,
) -> None:
    query = query.strip()[:120]
    if not query:
        await message.answer("Kino nomini yoki raqamli kodini yuboring.")
        return

    if query.isdigit():
        movie = await movies_q.get_detail(session, int(query))
        if movie is not None and (movie.is_active or is_admin):
            await send_movie_card(
                message.bot,
                session,
                user,
                movie,
                chat_id=message.chat.id,
                is_admin=is_admin,
            )
            return

    state = SearchState(mode="text", title=query, query=query)
    await render_state(
        message.bot, session, user, state, 0, chat_id=message.chat.id
    )


@router.callback_query(F.data == "menu:search")
async def search_menu_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SearchFlow.waiting)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>🔎 Qidirish movies</b>\n\n"
        "Kino <b>nomini</b> yoki raqamli <b>kodini</b> yuboring.\n\n"
        "Yoki bosh menyudan saralash turini tanlang.",
        InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="menu:home")]
            ]
        ),
    )


@router.message(Command("search"))
async def search_command(
    message: Message,
    command: CommandObject,
    session: AsyncSession,
    user: User,
    state: FSMContext,
    is_admin: bool = False,
) -> None:
    await state.clear()
    if command.args:
        await _run_text_search(
            message, session, user, command.args, is_admin=is_admin
        )
    else:
        await _prompt_search(message, state)


@router.message(
    StateFilter(SearchFlow.waiting),
    F.text,
    ~F.text.startswith("/"),
    ~F.text.in_(REPLY_BUTTONS),
)
async def search_text_state(
    message: Message,
    session: AsyncSession,
    user: User,
    state: FSMContext,
    is_admin: bool = False,
) -> None:
    if not message.text or message.text.startswith("/"):
        await _prompt_search(message, state)
        return
    await state.clear()
    await _run_text_search(message, session, user, message.text, is_admin=is_admin)


@router.message(F.text == BTN_SEARCH)
async def search_button(message: Message, state: FSMContext) -> None:
    await _prompt_search(message, state)


@router.message(F.text == BTN_TOP)
async def top_button(message: Message, session: AsyncSession, user: User) -> None:
    state = SearchState(mode="top", title="Eng yuqori reytingli")
    await render_state(message.bot, session, user, state, 0, chat_id=message.chat.id)


@router.message(Command("top"))
async def top_command(message: Message, session: AsyncSession, user: User) -> None:
    state = SearchState(mode="top", title="Eng yuqori reytingli")
    await render_state(message.bot, session, user, state, 0, chat_id=message.chat.id)


@router.message(F.text == BTN_RANDOM)
async def random_button(
    message: Message, session: AsyncSession, user: User, is_admin: bool = False
) -> None:
    movie = await movies_q.random_movie(session)
    if movie is None:
        await message.answer("Katalog hozircha bo‘sh.")
        return
    await send_movie_card(
        message.bot,
        session,
        user,
        movie,
        chat_id=message.chat.id,
        is_admin=is_admin,
    )


@router.message(Command("random"))
async def random_command(
    message: Message, session: AsyncSession, user: User, is_admin: bool = False
) -> None:
    await random_button(message, session, user, is_admin)


@router.message(F.text == BTN_GENRES)
async def genres_button(message: Message, session: AsyncSession) -> None:
    genres = await movies_q.list_genres(session)
    rows = [
        [
            InlineKeyboardButton(
                text=genre_text(genre.name), callback_data=f"browse:genre:{genre.id}"
            )
        ]
        for genre in genres
    ]
    await message.answer(
        "<b>🎭 Janr bo‘yicha izlash</b>",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=rows
            + [[InlineKeyboardButton(text="🏠 Bosh menyu", callback_data="menu:home")]]
        ),
    )


@router.callback_query(F.data == "browse:genres")
async def genres_callback(callback: CallbackQuery, session: AsyncSession) -> None:
    genres = await movies_q.list_genres(session)
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for genre in genres:
        pair.append(
            InlineKeyboardButton(
                text=genre_text(genre.name), callback_data=f"browse:genre:{genre.id}"
            )
        )
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    await callback.answer()
    await _send_choice_list(callback, "<b>🎭 Janr bo‘yicha izlash</b>", rows)


@router.callback_query(F.data.startswith("browse:genre:"))
async def genre_selected(
    callback: CallbackQuery, session: AsyncSession, user: User
) -> None:
    try:
        genre_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Janr noto‘g‘ri.", show_alert=True)
        return
    genre = await movies_q.get_genre(session, genre_id)
    if genre is None:
        await callback.answer("Janr topilmadi.", show_alert=True)
        return
    state = SearchState(mode="genre", title=genre_text(genre.name), genre_id=genre.id)
    await callback.answer()
    await render_state(callback.bot, session, user, state, 0, callback=callback)


@router.callback_query(F.data == "browse:years")
async def years_callback(callback: CallbackQuery, session: AsyncSession) -> None:
    years = await movies_q.list_years(session)
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for year in years:
        row.append(
            InlineKeyboardButton(text=str(year), callback_data=f"browse:year:{year}")
        )
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    await callback.answer()
    await _send_choice_list(callback, "<b>📅 Yil bo‘yicha izlash</b>", rows)


@router.callback_query(F.data.startswith("browse:year:"))
async def year_selected(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    try:
        year = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Yil noto‘g‘ri.", show_alert=True)
        return
    state = SearchState(mode="year", title=str(year), year=year)
    await callback.answer()
    await render_state(callback.bot, session, user, state, 0, callback=callback)


@router.callback_query(F.data == "browse:countries")
async def countries_callback(
    callback: CallbackQuery, session: AsyncSession, user: User
) -> None:
    countries = await movies_q.list_countries(session)
    state = SearchState(mode="country_choice", title="Mamlakatlar", countries=countries)
    search_cache.put(user.id, state)
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for index, country in enumerate(countries):
        row.append(
            InlineKeyboardButton(
                text=country[:40], callback_data=f"browse:country:{index}"
            )
        )
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    await callback.answer()
    if not rows:
        await safe_edit_text(callback, "<b>🌍 Mamlakatlar</b>\n\nMamlakatlar haqida hali ma’lumot yo‘q.")
        return
    await _send_choice_list(callback, "<b>🌍 Mamlakat bo‘yicha izlash</b>", rows)


@router.callback_query(F.data.startswith("browse:country:"))
async def country_selected(
    callback: CallbackQuery, session: AsyncSession, user: User
) -> None:
    cached = search_cache.get(user.id)
    if cached is None or cached.mode != "country_choice":
        await callback.answer("Mamlakatlar ro‘yxatini qayta oching.", show_alert=True)
        return
    try:
        index = int(callback.data.split(":")[2])
        country = cached.countries[index]
    except (ValueError, IndexError):
        await callback.answer("Mamlakat noto‘g‘ri.", show_alert=True)
        return
    state = SearchState(mode="country", title=country, country=country)
    await callback.answer()
    await render_state(callback.bot, session, user, state, 0, callback=callback)


@router.callback_query(F.data.startswith("browse:top:"))
async def top_callback(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    try:
        page = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        page = 0
    state = SearchState(mode="top", title="Eng yuqori reytingli")
    await callback.answer()
    await render_state(callback.bot, session, user, state, page, callback=callback)


@router.callback_query(F.data == "browse:random")
async def random_callback(
    callback: CallbackQuery, session: AsyncSession, user: User, is_admin: bool = False
) -> None:
    movie = await movies_q.random_movie(session)
    if movie is None:
        await callback.answer("Katalog hozircha bo‘sh.", show_alert=True)
        return
    await callback.answer()
    await send_movie_card(
        callback.bot,
        session,
        user,
        movie,
        chat_id=user.id,
        is_admin=is_admin,
    )


@router.callback_query(F.data.startswith("sres:"))
async def search_pagination(
    callback: CallbackQuery, session: AsyncSession, user: User
) -> None:
    state = search_cache.get(user.id)
    if state is None:
        await callback.answer("Qidiruv eskirgan. Yangi qidiruv boshlang.", show_alert=True)
        return
    try:
        page = int(callback.data.split(":")[1])
    except (ValueError, IndexError):
        page = 0
    await callback.answer()
    await render_state(callback.bot, session, user, state, page, callback=callback)


@router.message(
    StateFilter(None),
    F.text,
    ~F.text.startswith("/"),
    ~F.text.in_(REPLY_BUTTONS),
)
async def search_anything(
    message: Message,
    session: AsyncSession,
    user: User,
    is_admin: bool = False,
) -> None:
    """Convenience: plain text in a private chat is treated as a search."""
    if message.chat.type != "private":
        return
    await _run_text_search(
        message, session, user, message.text or "", is_admin=is_admin
    )
