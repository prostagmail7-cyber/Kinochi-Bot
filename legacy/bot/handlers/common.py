"""Handlerlar uchun umumiy yordamchilar: ro'yxat render, rol, welcome."""

from __future__ import annotations

import math
from html import escape

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.models import AdminRole, Language, MovieType, SavedType, User
from bot.database.queries import admins as admins_q
from bot.database.queries import genres as genres_q
from bot.database.queries import movies as movies_q
from bot.database.queries import saved as saved_q
from bot.database.queries import settings as settings_q
from bot.i18n import normalize_lang, t
from bot.keyboards.inline import back_to_menu_kb, movies_list_kb, premium_kb
from bot.keyboards.reply import main_menu_kb

PAGE_SIZE = 10


async def get_roles(session: AsyncSession, user: User) -> tuple[bool, bool]:
    """(is_admin, is_owner)"""
    is_owner = bool(settings.owner_id and user.tg_id == settings.owner_id)
    admin = await admins_q.get_by_user_id(session, user.id)
    if admin is not None and admin.role == AdminRole.OWNER:
        is_owner = True
    is_admin = is_owner or admin is not None or user.tg_id in settings.admin_id_set
    return is_admin, is_owner


async def send_welcome(
    target: Message | CallbackQuery,
    session: AsyncSession,
    user: User,
    lang,
    bot_username: str = "",
) -> None:
    lng = normalize_lang(lang)
    is_admin, is_owner = await get_roles(session, user)
    bot_name = f"@{bot_username}" if bot_username else "kino bot"
    name = user.full_name or "do'stim"
    lang_code = getattr(lng, "value", lng)
    custom = await settings_q.get_setting(session, f"welcome_text_{lang_code}")
    if custom and custom.strip():
        text = custom.replace("{bot_name}", bot_name).replace(
            "{name}", escape(name)
        )
    else:
        text = t(
            lng,
            "start.welcome",
            name=escape(name),
            bot_name=bot_name,
        )
    keyboard = main_menu_kb(lng, is_admin=is_admin, is_owner=is_owner)
    if isinstance(target, CallbackQuery):
        if target.message is not None:
            await target.message.answer(text, reply_markup=keyboard)
        else:
            await target.bot.send_message(target.from_user.id, text, reply_markup=keyboard)
    else:
        await target.answer(text, reply_markup=keyboard)


async def render_section(
    session: AsyncSession,
    lang,
    section: str,
    page: int = 1,
    extra: str = "",
    user_id: int | None = None,
) -> tuple[str, InlineKeyboardMarkup] | None:
    """Bo'lim sahifasini matn + klaviatura ko'rinishida qaytaradi."""
    lng = normalize_lang(lang)
    page = max(1, int(page or 1))
    offset = (page - 1) * PAGE_SIZE
    items = []
    total = 0
    header = ""

    if section == "movies":
        items, total = await movies_q.list_movies(
            session, offset=offset, limit=PAGE_SIZE, sort="new"
        )
        header = t(lng, "menu.movies")
    elif section == "top":
        items, total = await movies_q.list_movies(
            session, offset=offset, limit=PAGE_SIZE, sort="top"
        )
        header = t(lng, "menu.top")
    elif section == "serials":
        items, total = await movies_q.list_movies(
            session,
            offset=offset,
            limit=PAGE_SIZE,
            sort="new",
            movie_types=[MovieType.SERIAL, MovieType.ANIME],
        )
        header = t(lng, "menu.serials")
    elif section == "genre":
        try:
            genre_id = int(extra)
        except (TypeError, ValueError):
            return None
        genre = await genres_q.get_genre(session, genre_id)
        if genre is None:
            return None
        items, total = await movies_q.list_movies(
            session, genre_id=genre_id, offset=offset, limit=PAGE_SIZE, sort="new"
        )
        header = f"🎭 {escape(genre.display_name(lng))}"
    elif section == "search":
        if not extra:
            return None
        items, total = await movies_q.list_movies(
            session, query=extra, offset=offset, limit=PAGE_SIZE, sort="top"
        )
        if not items:
            return (
                t(lng, "search.no_results", query=escape(extra)),
                back_to_menu_kb(lng),
            )
        return (
            t(lng, "search.results", query=escape(extra), count=total),
            movies_list_kb(
                items,
                lng,
                section="search",
                page=page,
                total_pages=max(1, math.ceil(total / PAGE_SIZE)),
            ),
        )
    elif section == "favorites":
        if user_id is None:
            return None
        items, total = await saved_q.list_movies(
            session, user_id, SavedType.FAVORITE, offset=offset, limit=PAGE_SIZE
        )
        header = t(lng, "favorites.title")
        if not items:
            return t(lng, "favorites.empty"), back_to_menu_kb(lng)
    elif section == "later":
        if user_id is None:
            return None
        items, total = await saved_q.list_movies(
            session, user_id, SavedType.WATCH_LATER, offset=offset, limit=PAGE_SIZE
        )
        header = t(lng, "favorites.watch_later")
        if not items:
            return t(lng, "favorites.watch_later_empty"), back_to_menu_kb(lng)
    else:
        return None

    if not items:
        return t(lng, "common.not_found"), back_to_menu_kb(lng)

    total_pages = max(1, math.ceil(total / PAGE_SIZE))
    if page > total_pages:
        return await render_section(
            session, lang, section, total_pages, extra, user_id
        )

    text = f"{header}  ·  {total}"
    if section == "favorites":
        text = header
    if section in {"movies", "top", "serials", "genre"}:
        text = f"<b>{header}</b>  ·  {total}"

    keyboard = movies_list_kb(
        items,
        lng,
        section=section,
        page=page,
        total_pages=total_pages,
        extra=extra if section == "genre" else "",
    )
    return text, keyboard


async def safe_edit(
    callback: CallbackQuery,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
) -> None:
    """Xabarni tahrirlaydi; imkonsiz bo'lsa yangi xabar yuboradi."""
    if callback.message is None:
        await callback.bot.send_message(
            callback.from_user.id, text, reply_markup=keyboard
        )
        return
    try:
        await callback.message.edit_text(text, reply_markup=keyboard)
    except TelegramBadRequest:
        await callback.message.answer(text, reply_markup=keyboard)


async def show_premium_gate(callback: CallbackQuery, lang, movie) -> None:
    """Premium kino uchun to'siq ekranini ko'rsatadi."""
    from bot.utils.formatting import fmt_price

    price = getattr(movie, "price", 0) or settings.default_movie_price
    text = (
        f"{t(lang, 'movie.premium_required')}\n\n"
        f"{t(lang, 'premium.text')}"
    )
    keyboard = premium_kb(
        lang,
        price_1m=fmt_price(settings.price_1m),
        price_3m=fmt_price(settings.price_3m),
        movie=movie,
        movie_price=fmt_price(price),
    )
    await safe_edit(callback, text, keyboard)
    await callback.answer()
