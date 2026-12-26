"""Admin panel: kino/serial qo'shish, tahrirlash, o'chirish, ro'yxat."""

from __future__ import annotations

import asyncio
import logging
import math
from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Movie, MovieType
from bot.database.queries import audit as audit_q
from bot.database.queries import channels as channels_q
from bot.database.queries import episodes as episodes_q
from bot.database.queries import genres as genres_q
from bot.database.queries import movies as movies_q
from bot.database.queries import settings as settings_q
from bot.database.queries import stats as stats_q
from bot.database.queries import users as users_q
from bot.filters.admin import IsAdmin
from bot.handlers.common import safe_edit
from bot.i18n import t
from bot.keyboards.admin import (
    QUALITIES,
    admin_item_kb,
    admin_list_kb,
    back_to_admin_kb,
    broadcast_confirm_kb,
    delete_confirm_kb,
    edit_fields_kb,
    episode_view_kb,
    episodes_admin_kb,
    genre_select_kb,
    more_episodes_kb,
    movie_type_kb,
    post_result_kb,
    premium_choice_kb,
    quality_kb,
    save_confirm_kb,
    stats_kb,
)
from bot.keyboards.callbacks import AdminCB, AdminGenreCB, ConfirmCB
from bot.keyboards.reply import (
    admin_menu_kb,
    cancel_kb,
    skip_cancel_kb,
)
from bot.services import posting
from bot.states.admin import (
    AddEpisode,
    AddMovie,
    AddSerial,
    Broadcast,
    DeleteMovie,
    EditMovie,
    PostMovie,
)
from bot.utils.formatting import fmt_number, fmt_price, movie_card_text
from bot.utils.menu_texts import admin_texts, common_texts, menu_texts

router = Router(name="admin")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

logger = logging.getLogger(__name__)

LIST_PER_PAGE = 8

_TYPE_KEYS = {
    MovieType.MOVIE: "admin.type_movie",
    MovieType.SERIAL: "admin.type_serial",
    MovieType.ANIME: "admin.type_anime",
    MovieType.CARTOON: "admin.type_cartoon",
}

_CANCEL_TEXTS = common_texts("cancel") | common_texts("main_menu")
_SKIP_TEXTS = common_texts("skip")
_FLOW_STATES = (
    AddMovie,
    AddSerial,
    AddEpisode,
    EditMovie,
    DeleteMovie,
    PostMovie,
    Broadcast,
)


# ------------------------------------------------------------------
#  Yordamchilar
# ------------------------------------------------------------------
def _text(message: Message) -> str:
    return (message.text or "").strip()


def _optional_text(message: Message) -> str | None:
    value = _text(message)
    if not value or value in _SKIP_TEXTS:
        return None
    return value[:1000]


def _file_id(message: Message) -> str | None:
    if message.video is not None:
        return message.video.file_id
    if message.photo:
        return message.photo[-1].file_id
    if message.document is not None:
        return message.document.file_id
    value = _text(message)
    if value and value not in _SKIP_TEXTS and len(value) >= 20 and " " not in value:
        return value
    return None


def _parse_int(value: str) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_float(value: str) -> float | None:
    try:
        return float(value.replace(",", "."))
    except (TypeError, ValueError):
        return None


def _year_suffix(movie: Movie) -> str:
    return f" ({movie.year})" if movie.year else ""


async def _audit(
    session: AsyncSession,
    event: Message | CallbackQuery,
    action: str,
    **details: object,
) -> None:
    from_user = getattr(event, "from_user", None)
    await audit_q.log_action(
        session,
        admin_user_id=getattr(from_user, "id", None),
        action=action,
        details=details,
    )


def _premium_label(movie: Movie, lang) -> str:
    return t(lang, "common.yes") if movie.is_premium else t(lang, "common.no")


async def _item_text(movie: Movie, lang) -> str:
    return t(
        lang,
        "admin.item_title",
        title=escape(movie.title),
        year=_year_suffix(movie),
        code=escape(movie.code),
        type=t(lang, _TYPE_KEYS.get(movie.movie_type, "admin.type_movie")),
        premium=_premium_label(movie, lang),
        views=fmt_number(movie.views),
    )


async def _send_item(
    target: Message | CallbackQuery,
    movie: Movie,
    lang,
    *,
    edit: bool = False,
) -> None:
    text = await _item_text(movie, lang)
    if edit:
        text += "\n\n" + t(lang, "admin.edit_choose_field")
        keyboard = edit_fields_kb(lang)
    else:
        keyboard = admin_item_kb(movie, lang)
    if isinstance(target, CallbackQuery):
        await safe_edit(target, text, keyboard)
    else:
        await target.answer(text, reply_markup=keyboard)


async def _genre_names(
    session: AsyncSession, genre_ids: list[int], lang
) -> str:
    names: list[str] = []
    for genre_id in genre_ids:
        genre = await genres_q.get_genre(session, genre_id)
        if genre is not None:
            names.append(genre.display_name(lang))
    return ", ".join(names)


async def _summary(session: AsyncSession, data: dict, lang) -> str:
    movie_type = data.get("movie_type", MovieType.MOVIE.value)
    try:
        type_key = _TYPE_KEYS[MovieType(movie_type)]
    except ValueError:
        type_key = "admin.type_movie"
    genres = await _genre_names(session, data.get("genres", []), lang)
    premium = t(lang, "common.yes") if data.get("is_premium") else t(lang, "common.no")

    lines = [
        f"🎬 <b>{escape(str(data.get('title', '—')))}</b>",
        f"🔢 <code>{escape(str(data.get('code', '—')))}</code>",
        f"📺 {t(lang, type_key)}",
    ]
    if data.get("year"):
        lines.append(f"📅 {data['year']}")
    if genres:
        lines.append(f"🎭 {escape(genres)}")
    if data.get("country"):
        lines.append(f"🌍 {escape(str(data['country']))}")
    if data.get("language"):
        lines.append(f"🗣 {escape(str(data['language']))}")
    if data.get("quality"):
        lines.append(f"📺 {escape(str(data['quality']))}")
    if data.get("duration"):
        lines.append(f"⏱ {data['duration']} min")
    if data.get("rating"):
        lines.append(f"⭐ {data['rating']}")
    if data.get("actors"):
        lines.append(f"👤 {escape(str(data['actors']))}")
    if data.get("director"):
        lines.append(f"🎬 {escape(str(data['director']))}")
    lines.append(f"💎 {premium}")
    if data.get("is_premium"):
        price = int(data.get("price") or 0)
        lines.append("💰 " + (fmt_price(price) if price else "—"))
    lines.append("🎥 " + t(lang, "common.yes"))
    if data.get("episodes"):
        lines.append(f"📺 {t(lang, 'serial.choose_episode')} {len(data['episodes'])}")
    return "\n".join(lines)


async def _render_list(
    target: Message | CallbackQuery,
    session: AsyncSession,
    lang,
    page: int = 1,
) -> None:
    page = max(1, int(page or 1))
    total = 0
    items: list[Movie] = []
    total_pages = 1

    items, total = await movies_q.list_movies(
        session,
        offset=(page - 1) * LIST_PER_PAGE,
        limit=LIST_PER_PAGE,
        sort="new",
        active_only=False,
    )
    total_pages = max(1, math.ceil(total / LIST_PER_PAGE))
    if page > total_pages:
        page = total_pages
        items, total = await movies_q.list_movies(
            session,
            offset=(page - 1) * LIST_PER_PAGE,
            limit=LIST_PER_PAGE,
            sort="new",
            active_only=False,
        )

    if not items:
        text = t(lang, "admin.no_movies")
        keyboard = back_to_admin_kb(lang)
        if isinstance(target, CallbackQuery):
            await safe_edit(target, text, keyboard)
        else:
            await target.answer(text, reply_markup=admin_menu_kb(lang))
        return

    text = t(lang, "admin.list_title", total=total)
    keyboard = admin_list_kb(items, lang, page, total_pages)
    if isinstance(target, CallbackQuery):
        await safe_edit(target, text, keyboard)
    else:
        await target.answer(text, reply_markup=keyboard)


async def _formatted_stats(session: AsyncSession, lang) -> str:
    overview = await stats_q.get_overview(session)
    extra = await stats_q.get_owner_extra(session)
    top = await stats_q.top_movies(session, limit=5)
    daily = await stats_q.daily_new_users(session, days=7)

    lines = [
        t(lang, "admin.stats_title"),
        "━━━━━━━━━━━━━━",
        t(lang, "admin.stats_users", count=fmt_number(overview["users"])),
        t(lang, "admin.stats_today", count=fmt_number(overview["today_users"])),
        t(lang, "admin.stats_premium", count=fmt_number(overview["premium"])),
        t(lang, "admin.stats_movies", count=fmt_number(overview["movies"])),
        t(lang, "admin.stats_episodes", count=fmt_number(extra["episodes"])),
        t(lang, "admin.stats_views", count=fmt_number(overview["views"])),
        t(lang, "admin.stats_revenue", amount=fmt_price(overview["revenue"])),
        t(lang, "admin.stats_payments", count=fmt_number(extra["payments"])),
        t(
            lang,
            "admin.stats_channels",
            force=fmt_number(extra["force_channels"]),
            post=fmt_number(extra["post_channels"]),
        ),
        t(lang, "admin.stats_promos", count=fmt_number(extra["active_promos"])),
    ]

    if top:
        lines += ["", t(lang, "admin.stats_top_title")]
        for index, (title, views) in enumerate(top, start=1):
            lines.append(
                t(
                    lang,
                    "admin.stats_top_line",
                    i=index,
                    title=escape(str(title)),
                    views=fmt_number(views),
                )
            )

    if daily:
        lines += ["", t(lang, "admin.stats_daily_title")]
        for day, count in daily:
            label = str(day)[5:] if day else "—"
            lines.append(
                t(lang, "admin.stats_daily_line", day=label, count=fmt_number(count))
            )

    return "\n".join(lines)


async def _back_to_panel(
    target: Message | CallbackQuery, lang
) -> None:
    text = t(lang, "admin.panel_title")
    if isinstance(target, CallbackQuery):
        if target.message is not None:
            await target.message.answer(text, reply_markup=admin_menu_kb(lang))
        else:
            await target.bot.send_message(
                target.from_user.id, text, reply_markup=admin_menu_kb(lang)
            )
        await target.answer()
    else:
        await target.answer(text, reply_markup=admin_menu_kb(lang))


# ------------------------------------------------------------------
#  Panel va bekor qilish
# ------------------------------------------------------------------
@router.message(Command("admin"))
@router.message(StateFilter(None), F.text.in_(menu_texts("admin")))
async def open_panel(message: Message, state: FSMContext, lang) -> None:
    await state.clear()
    await _back_to_panel(message, lang)


@router.message(
    StateFilter(*_FLOW_STATES),
    F.text.in_(_CANCEL_TEXTS),
)
@router.message(
    Command("cancel"),
    StateFilter(*_FLOW_STATES),
)
async def cancel_flow(message: Message, state: FSMContext, lang) -> None:
    await state.clear()
    await _back_to_panel(message, lang)


@router.callback_query(AdminCB.filter(F.action == "panel"))
async def panel_callback(callback: CallbackQuery, state: FSMContext, lang) -> None:
    await state.clear()
    await _back_to_panel(callback, lang)


@router.callback_query(AdminCB.filter(F.action == "noop"))
async def noop_callback(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(ConfirmCB.filter(F.action == "cancel_save"))
async def cancel_save(
    callback: CallbackQuery, state: FSMContext, lang
) -> None:
    await state.clear()
    await _back_to_panel(callback, lang)


# ------------------------------------------------------------------
#  Kino qo'shish
# ------------------------------------------------------------------
@router.message(StateFilter(None), F.text.in_(admin_texts("add_movie")))
async def add_movie_start(message: Message, state: FSMContext, lang) -> None:
    await state.clear()
    await state.set_state(AddMovie.title)
    await state.update_data(
        genres=[],
        movie_type=MovieType.MOVIE.value,
        is_premium=False,
        price=0,
    )
    await message.answer(t(lang, "admin.ask_title"), reply_markup=cancel_kb(lang))


@router.message(AddMovie.title, F.text)
async def add_movie_title(message: Message, state: FSMContext, lang) -> None:
    title = _text(message)
    if len(title) < 2:
        await message.answer(t(lang, "admin.invalid_input"))
        return
    await state.update_data(title=title[:255])
    await state.set_state(AddMovie.code)
    await message.answer(t(lang, "admin.ask_code"))


@router.message(AddMovie.code, F.text)
async def add_movie_code(
    message: Message, session: AsyncSession, state: FSMContext, lang
) -> None:
    code = _text(message)
    if not code or len(code) > 32:
        await message.answer(t(lang, "admin.invalid_input"))
        return
    if await movies_q.get_by_code(session, code) is not None:
        await message.answer(t(lang, "admin.invalid_code"))
        return
    await state.update_data(code=code)
    await state.set_state(AddMovie.year)
    await message.answer(
        t(lang, "admin.ask_year"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddMovie.year, F.text)
async def add_movie_year(message: Message, state: FSMContext, lang) -> None:
    value = _optional_text(message)
    if value is not None:
        year = _parse_int(value)
        if year is None or not (1900 <= year <= 2100):
            await message.answer(t(lang, "admin.invalid_year"))
            return
        await state.update_data(year=year)
    else:
        await state.update_data(year=None)
    await state.set_state(AddMovie.movie_type)
    await message.answer(t(lang, "admin.ask_type"), reply_markup=movie_type_kb(lang))


@router.callback_query(
    StateFilter(AddMovie.movie_type), AdminCB.filter(F.action.startswith("type_"))
)
async def add_movie_type(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    value = callback_data.action.removeprefix("type_")
    if value not in {m.value for m in MovieType}:
        await callback.answer(t(lang, "admin.invalid_input"), show_alert=True)
        return
    await state.update_data(movie_type=value)
    genres = await genres_q.list_genres(session)
    await state.set_state(AddMovie.genres)
    await safe_edit(
        callback,
        t(lang, "admin.genres_hint"),
        genre_select_kb(genres, set(), lang),
    )
    await callback.answer()


@router.message(AddMovie.country, F.text)
async def add_movie_country(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(country=_optional_text(message))
    await state.set_state(AddMovie.language)
    await message.answer(
        t(lang, "admin.ask_language"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddMovie.language, F.text)
async def add_movie_language(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(language=_optional_text(message))
    await state.set_state(AddMovie.quality)
    await message.answer(t(lang, "admin.ask_quality"), reply_markup=quality_kb(lang))


@router.message(AddMovie.duration, F.text)
async def add_movie_duration(message: Message, state: FSMContext, lang) -> None:
    value = _optional_text(message)
    if value is not None:
        duration = _parse_int(value)
        if duration is None or not (1 <= duration <= 1000):
            await message.answer(t(lang, "admin.invalid_duration"))
            return
        await state.update_data(duration=duration)
    else:
        await state.update_data(duration=None)
    await state.set_state(AddMovie.rating)
    await message.answer(
        t(lang, "admin.ask_rating"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddMovie.rating, F.text)
async def add_movie_rating(message: Message, state: FSMContext, lang) -> None:
    value = _optional_text(message)
    if value is not None:
        rating = _parse_float(value)
        if rating is None or not (0 <= rating <= 10):
            await message.answer(t(lang, "admin.invalid_rating"))
            return
        await state.update_data(rating=rating)
    else:
        await state.update_data(rating=0.0)
    await state.set_state(AddMovie.actors)
    await message.answer(
        t(lang, "admin.ask_actors"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddMovie.actors, F.text)
async def add_movie_actors(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(actors=_optional_text(message))
    await state.set_state(AddMovie.director)
    await message.answer(
        t(lang, "admin.ask_director"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddMovie.director, F.text)
async def add_movie_director(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(director=_optional_text(message))
    await state.set_state(AddMovie.description_uz)
    await message.answer(
        t(lang, "admin.ask_desc_uz"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddMovie.description_uz, F.text)
async def add_movie_desc_uz(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(description_uz=_optional_text(message) or "")
    await state.set_state(AddMovie.description_ru)
    await message.answer(
        t(lang, "admin.ask_desc_ru"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddMovie.description_ru, F.text)
async def add_movie_desc_ru(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(description_ru=_optional_text(message) or "")
    await state.set_state(AddMovie.poster)
    await message.answer(
        t(lang, "admin.ask_poster"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddMovie.poster, F.photo | F.text)
async def add_movie_poster(message: Message, state: FSMContext, lang) -> None:
    file_id = _file_id(message)
    await state.update_data(poster=file_id)
    await state.set_state(AddMovie.video)
    await message.answer(
        t(lang, "admin.ask_video"), reply_markup=cancel_kb(lang)
    )


@router.message(AddMovie.video, F.video | F.document | F.text)
async def add_movie_video(message: Message, state: FSMContext, lang) -> None:
    file_id = _file_id(message)
    if file_id is None:
        await message.answer(t(lang, "admin.video_required"))
        return
    await state.update_data(video=file_id)
    await state.set_state(AddMovie.trailer)
    await message.answer(
        t(lang, "admin.ask_trailer"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddMovie.trailer, F.video | F.document | F.text)
async def add_movie_trailer(message: Message, state: FSMContext, lang) -> None:
    trailer = _file_id(message)
    await state.update_data(trailer=trailer)
    await state.set_state(AddMovie.premium)
    await message.answer(
        t(lang, "admin.ask_premium"), reply_markup=premium_choice_kb(lang)
    )


@router.message(AddMovie.price, F.text)
async def add_movie_price(
    message: Message, session: AsyncSession, state: FSMContext, lang
) -> None:
    price = _parse_int(_text(message))
    if price is None or price < 0:
        await message.answer(t(lang, "admin.invalid_number"))
        return
    await state.update_data(price=price)
    await state.set_state(AddMovie.confirm)
    data = await state.get_data()
    summary = await _summary(session, data, lang)
    await message.answer(
        t(lang, "admin.confirm_save", summary=summary),
        reply_markup=save_confirm_kb(lang),
    )


# ------------------------------------------------------------------
#  Umumiy inline callbacklar (tur / sifat / premium / janr)
# ------------------------------------------------------------------
@router.callback_query(
    StateFilter(AddMovie.quality, AddSerial.quality, EditMovie.enter_value),
    AdminCB.filter(F.action.startswith("quality_")),
)
async def quality_selected(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    quality = callback_data.action.removeprefix("quality_")
    if quality not in QUALITIES:
        await callback.answer(t(lang, "admin.invalid_input"), show_alert=True)
        return

    current = await state.get_state()
    data = await state.get_data()

    if current == AddMovie.quality.state:
        await state.update_data(quality=quality)
        await state.set_state(AddMovie.duration)
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.ask_duration"), reply_markup=skip_cancel_kb(lang)
            )
    elif current == AddSerial.quality.state:
        await state.update_data(quality=quality)
        await state.set_state(AddSerial.description_uz)
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.ask_desc_uz"), reply_markup=skip_cancel_kb(lang)
            )
    else:
        movie = await movies_q.get_by_id(session, data.get("edit_movie_id", 0))
        if movie is None:
            await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
            return
        movie.quality = quality
        await _audit(
            session,
            callback,
            "movie_edit",
            code=movie.code,
            field="quality",
            value=quality,
        )
        await session.commit()
        await state.set_state(EditMovie.choose_field)
        if callback.message is not None:
            await callback.message.answer(t(lang, "admin.updated_ok"))
        await _send_item(callback, movie, lang, edit=True)

    await callback.answer()


@router.callback_query(
    StateFilter(AddMovie.premium, AddSerial.premium, EditMovie.enter_value),
    AdminCB.filter(F.action.in_({"premium_yes", "premium_no"})),
)
async def premium_selected(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    is_premium = callback_data.action == "premium_yes"
    current = await state.get_state()
    data = await state.get_data()

    if current == AddMovie.premium:
        await state.update_data(is_premium=is_premium)
        if is_premium:
            await state.set_state(AddMovie.price)
            if callback.message is not None:
                await callback.message.answer(
                    t(lang, "admin.ask_price_hint"), reply_markup=cancel_kb(lang)
                )
        else:
            await state.update_data(price=0)
            await state.set_state(AddMovie.confirm)
            summary = await _summary(session, await state.get_data(), lang)
            text = t(lang, "admin.confirm_save", summary=summary)
            if callback.message is not None:
                await callback.message.answer(text, reply_markup=save_confirm_kb(lang))
    elif current == AddSerial.premium:
        await state.update_data(is_premium=is_premium)
        if is_premium:
            await state.set_state(AddSerial.price)
            if callback.message is not None:
                await callback.message.answer(
                    t(lang, "admin.ask_price_hint"), reply_markup=cancel_kb(lang)
                )
        else:
            await state.update_data(price=0)
            await state.set_state(AddSerial.season)
            if callback.message is not None:
                await callback.message.answer(
                    t(lang, "admin.ask_season"), reply_markup=cancel_kb(lang)
                )
    else:
        movie = await movies_q.get_by_id(session, data.get("edit_movie_id", 0))
        if movie is None:
            await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
            return
        movie.is_premium = is_premium
        await _audit(
            session,
            callback,
            "movie_edit",
            code=movie.code,
            field="is_premium",
            value=is_premium,
        )
        await session.commit()
        await state.set_state(EditMovie.choose_field)
        if callback.message is not None:
            await callback.message.answer(t(lang, "admin.updated_ok"))
        await _send_item(callback, movie, lang, edit=True)

    await callback.answer()


@router.callback_query(
    StateFilter(AddMovie.genres, AddSerial.genres, EditMovie.choose_genres),
    AdminGenreCB.filter(),
)
async def genre_toggle(
    callback: CallbackQuery,
    callback_data: AdminGenreCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    data = await state.get_data()
    selected = set(data.get("genres", []))
    if callback_data.genre_id in selected:
        selected.discard(callback_data.genre_id)
    else:
        selected.add(callback_data.genre_id)
    await state.update_data(genres=sorted(selected))

    genres = await genres_q.list_genres(session)
    await safe_edit(
        callback,
        t(lang, "admin.genres_hint"),
        genre_select_kb(genres, selected, lang),
    )
    await callback.answer()


@router.callback_query(
    StateFilter(AddMovie.genres, AddSerial.genres, EditMovie.choose_genres),
    AdminCB.filter(F.action == "genres_done"),
)
async def genres_done(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    current = await state.get_state()
    data = await state.get_data()
    genre_ids = data.get("genres", [])

    if current == AddMovie.genres.state:
        await state.set_state(AddMovie.country)
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.ask_country"), reply_markup=skip_cancel_kb(lang)
            )
        await callback.answer()
        return

    if current == AddSerial.genres.state:
        await state.set_state(AddSerial.country)
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.ask_country"), reply_markup=skip_cancel_kb(lang)
            )
        await callback.answer()
        return

    movie = await movies_q.get_by_id(session, data.get("edit_movie_id", 0))
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return

    selected_genres = []
    for genre_id in genre_ids:
        genre = await genres_q.get_genre(session, genre_id)
        if genre is not None:
            selected_genres.append(genre)
    movie.genres = selected_genres
    await _audit(
        session,
        callback,
        "movie_edit",
        code=movie.code,
        field="genres",
        value=len(selected_genres),
    )
    await session.commit()
    await state.set_state(EditMovie.choose_field)
    await callback.answer(t(lang, "admin.updated_ok"))
    await _send_item(callback, movie, lang, edit=True)


# ------------------------------------------------------------------
#  Saqlash
# ------------------------------------------------------------------
async def _save_movie(
    session: AsyncSession,
    data: dict,
    lang,
) -> Movie:
    genres = []
    for genre_id in data.get("genres", []):
        genre = await genres_q.get_genre(session, genre_id)
        if genre is not None:
            genres.append(genre)

    return await movies_q.create_movie(
        session,
        code=str(data["code"]),
        title=str(data["title"]),
        year=data.get("year"),
        description_uz=data.get("description_uz", ""),
        description_ru=data.get("description_ru", ""),
        poster_file_id=data.get("poster"),
        video_file_id=data.get("video"),
        trailer_file_id=data.get("trailer"),
        movie_type=MovieType(data.get("movie_type", MovieType.MOVIE.value)),
        country=data.get("country"),
        language=data.get("language"),
        quality=data.get("quality"),
        duration=data.get("duration"),
        rating=float(data.get("rating") or 0.0),
        actors=data.get("actors"),
        director=data.get("director"),
        is_premium=bool(data.get("is_premium")),
        price=int(data.get("price") or 0),
        genres=genres,
    )


@router.callback_query(
    StateFilter(AddMovie.confirm, AddSerial.confirm),
    ConfirmCB.filter(F.action == "save_movie"),
)
async def save_movie(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    bot: Bot,
    lang,
    bot_username: str = "",
) -> None:
    data = await state.get_data()
    current = await state.get_state()

    try:
        if current == AddSerial.confirm.state:
            movie = await _save_movie(session, data, lang)
            movie.movie_type = MovieType.SERIAL
            episodes = data.get("episodes", [])
            for episode in episodes:
                await episodes_q.add_episode(
                    session,
                    movie_id=movie.id,
                    season=int(episode.get("season", 1)),
                    episode_num=int(episode.get("episode_num", 1)),
                    video_file_id=str(episode["video"]),
                    title=episode.get("title"),
                    is_premium=bool(data.get("is_premium")),
                )
            await _audit(
                session,
                callback,
                "movie_add",
                code=movie.code,
                title=movie.title,
                type=movie.movie_type.value,
                episodes=len(episodes),
            )
            await session.commit()
            text = t(
                lang,
                "admin.serial_saved",
                code=escape(movie.code),
                count=len(episodes),
            )
        else:
            movie = await _save_movie(session, data, lang)
            await _audit(
                session,
                callback,
                "movie_add",
                code=movie.code,
                title=movie.title,
                type=movie.movie_type.value,
            )
            await session.commit()
            text = t(lang, "admin.saved_ok", code=escape(movie.code))
    except Exception:
        logger.exception("Kino saqlashda xatolik")
        await session.rollback()
        await callback.answer(t(lang, "errors.generic"), show_alert=True)
        return

    auto_post = await settings_q.get_bool(
        session, "auto_post_enabled", default=False
    )
    if auto_post:
        try:
            post_result = await posting.post_movie(
                bot, session, movie, lang=lang, bot_username=bot_username
            )
            if post_result.sent:
                text += "\n\n" + t(
                    lang, "admin.post_auto_suffix", sent=post_result.sent
                )
        except Exception:
            logger.exception("Avto-post yuborishda xatolik")

    await state.clear()
    if callback.message is not None:
        await callback.message.answer(text, reply_markup=admin_menu_kb(lang))
    await callback.answer(t(lang, "common.saved"))


# ------------------------------------------------------------------
#  Serial qo'shish
# ------------------------------------------------------------------
@router.message(StateFilter(None), F.text.in_(admin_texts("add_serial")))
async def add_serial_start(message: Message, state: FSMContext, lang) -> None:
    await state.clear()
    await state.set_state(AddSerial.title)
    await state.update_data(
        genres=[],
        movie_type=MovieType.SERIAL.value,
        is_premium=False,
        price=0,
        episodes=[],
    )
    await message.answer(t(lang, "admin.ask_title"), reply_markup=cancel_kb(lang))


@router.message(AddSerial.title, F.text)
async def add_serial_title(message: Message, state: FSMContext, lang) -> None:
    title = _text(message)
    if len(title) < 2:
        await message.answer(t(lang, "admin.invalid_input"))
        return
    await state.update_data(title=title[:255])
    await state.set_state(AddSerial.code)
    await message.answer(t(lang, "admin.ask_code"))


@router.message(AddSerial.code, F.text)
async def add_serial_code(
    message: Message, session: AsyncSession, state: FSMContext, lang
) -> None:
    code = _text(message)
    if not code or len(code) > 32:
        await message.answer(t(lang, "admin.invalid_input"))
        return
    if await movies_q.get_by_code(session, code) is not None:
        await message.answer(t(lang, "admin.invalid_code"))
        return
    await state.update_data(code=code)
    await state.set_state(AddSerial.year)
    await message.answer(
        t(lang, "admin.ask_year"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddSerial.year, F.text)
async def add_serial_year(
    message: Message, session: AsyncSession, state: FSMContext, lang
) -> None:
    value = _optional_text(message)
    if value is not None:
        year = _parse_int(value)
        if year is None or not (1900 <= year <= 2100):
            await message.answer(t(lang, "admin.invalid_year"))
            return
        await state.update_data(year=year)
    else:
        await state.update_data(year=None)
    await state.set_state(AddSerial.genres)
    genres = await genres_q.list_genres(session)
    await message.answer(
        t(lang, "admin.genres_hint"),
        reply_markup=genre_select_kb(genres, set(), lang),
    )


@router.message(AddSerial.country, F.text)
async def add_serial_country(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(country=_optional_text(message))
    await state.set_state(AddSerial.language)
    await message.answer(
        t(lang, "admin.ask_language"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddSerial.language, F.text)
async def add_serial_language(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(language=_optional_text(message))
    await state.set_state(AddSerial.quality)
    await message.answer(t(lang, "admin.ask_quality"), reply_markup=quality_kb(lang))


@router.message(AddSerial.description_uz, F.text)
async def add_serial_desc_uz(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(description_uz=_optional_text(message) or "")
    await state.set_state(AddSerial.description_ru)
    await message.answer(
        t(lang, "admin.ask_desc_ru"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddSerial.description_ru, F.text)
async def add_serial_desc_ru(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(description_ru=_optional_text(message) or "")
    await state.set_state(AddSerial.poster)
    await message.answer(
        t(lang, "admin.ask_poster"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddSerial.poster, F.photo | F.text)
async def add_serial_poster(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(poster=_file_id(message))
    await state.set_state(AddSerial.premium)
    await message.answer(
        t(lang, "admin.ask_premium"), reply_markup=premium_choice_kb(lang)
    )


@router.message(AddSerial.price, F.text)
async def add_serial_price(message: Message, state: FSMContext, lang) -> None:
    price = _parse_int(_text(message))
    if price is None or price < 0:
        await message.answer(t(lang, "admin.invalid_number"))
        return
    await state.update_data(price=price)
    await state.set_state(AddSerial.season)
    await message.answer(t(lang, "admin.ask_season"), reply_markup=cancel_kb(lang))


@router.message(AddSerial.season, F.text)
async def add_serial_season(message: Message, state: FSMContext, lang) -> None:
    season = _parse_int(_text(message))
    if season is None or not (1 <= season <= 100):
        await message.answer(t(lang, "admin.invalid_number"))
        return
    await state.update_data(season=season)
    await state.set_state(AddSerial.episode_num)
    await message.answer(t(lang, "admin.ask_episode_num"))


@router.message(AddSerial.episode_num, F.text)
async def add_serial_episode_num(
    message: Message, state: FSMContext, lang
) -> None:
    number = _parse_int(_text(message))
    if number is None or number < 1:
        await message.answer(t(lang, "admin.invalid_number"))
        return
    await state.update_data(episode_num=number)
    await state.set_state(AddSerial.episode_title)
    await message.answer(
        t(lang, "admin.ask_episode_title"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddSerial.episode_title, F.text)
async def add_serial_episode_title(
    message: Message, state: FSMContext, lang
) -> None:
    await state.update_data(episode_title=_optional_text(message))
    await state.set_state(AddSerial.episode_video)
    await message.answer(
        t(lang, "admin.ask_episode_video"), reply_markup=cancel_kb(lang)
    )


@router.message(AddSerial.episode_video, F.video | F.document | F.text)
async def add_serial_episode_video(
    message: Message, state: FSMContext, lang
) -> None:
    file_id = _file_id(message)
    if file_id is None:
        await message.answer(t(lang, "admin.video_required"))
        return

    data = await state.get_data()
    episodes = list(data.get("episodes", []))
    episodes.append(
        {
            "season": data.get("season", 1),
            "episode_num": data.get("episode_num", 1),
            "title": data.get("episode_title"),
            "video": file_id,
        }
    )
    await state.update_data(episodes=episodes)
    await state.set_state(AddSerial.more_episodes)
    await message.answer(
        t(lang, "admin.ask_more"), reply_markup=more_episodes_kb(lang)
    )


@router.callback_query(
    StateFilter(AddSerial.more_episodes),
    AdminCB.filter(F.action.in_({"more_yes", "more_no"})),
)
async def add_serial_more(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    data = await state.get_data()
    if callback_data.action == "more_yes":
        episodes = data.get("episodes", [])
        last_number = int(episodes[-1]["episode_num"]) if episodes else 0
        await state.update_data(episode_num=last_number + 1)
        await state.set_state(AddSerial.episode_num)
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.ask_episode_num"), reply_markup=cancel_kb(lang)
            )
        await callback.answer()
        return

    await state.set_state(AddSerial.confirm)
    summary = await _summary(session, data, lang)
    text = t(lang, "admin.confirm_save", summary=summary)
    if callback.message is not None:
        await callback.message.answer(text, reply_markup=save_confirm_kb(lang))
    await callback.answer()


# ------------------------------------------------------------------
#  Ro'yxat / kartochka / oldindan ko'rish
# ------------------------------------------------------------------
@router.message(StateFilter(None), F.text.in_(menu_texts("movies_list")))
async def movies_list(message: Message, session: AsyncSession, lang) -> None:
    await _render_list(message, session, lang, 1)


@router.callback_query(AdminCB.filter(F.action == "list"))
async def list_callback(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    lang,
) -> None:
    await _render_list(callback, session, lang, callback_data.item_id)
    await callback.answer()


@router.callback_query(AdminCB.filter(F.action == "item"))
async def item_callback(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    lang,
) -> None:
    movie = await movies_q.get_by_id(session, callback_data.item_id)
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return
    await _send_item(callback, movie, lang)
    await callback.answer()


@router.callback_query(AdminCB.filter(F.action == "preview"))
async def preview_callback(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    lang,
) -> None:
    movie = await movies_q.get_by_id(session, callback_data.item_id)
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return
    if callback.message is not None:
        await callback.message.answer(
            movie_card_text(movie, lang),
            reply_markup=admin_item_kb(movie, lang),
        )
    await callback.answer()


# ------------------------------------------------------------------
#  Qidirish / tahrirlash
# ------------------------------------------------------------------
@router.message(
    StateFilter(None),
    F.text.in_(admin_texts("edit_movie") | menu_texts("find_code")),
)
async def edit_start(message: Message, state: FSMContext, lang) -> None:
    await state.clear()
    await state.set_state(EditMovie.choose_movie)
    await message.answer(
        t(lang, "admin.choose_movie"), reply_markup=cancel_kb(lang)
    )


@router.message(EditMovie.choose_movie, F.text)
async def edit_choose_movie(
    message: Message, session: AsyncSession, state: FSMContext, lang
) -> None:
    query = _text(message)
    if not query:
        await message.answer(t(lang, "admin.choose_movie"))
        return

    movie = await movies_q.get_by_code(session, query)
    if movie is not None:
        await state.set_state(EditMovie.choose_field)
        await state.update_data(edit_movie_id=movie.id)
        await _send_item(message, movie, lang, edit=True)
        return

    items = await movies_q.search_movies(session, query, limit=LIST_PER_PAGE)
    if not items:
        await message.answer(t(lang, "admin.movie_not_found"))
        return
    if len(items) == 1:
        movie = items[0]
        await state.set_state(EditMovie.choose_field)
        await state.update_data(edit_movie_id=movie.id)
        await _send_item(message, movie, lang, edit=True)
        return

    await message.answer(
        t(lang, "admin.list_title", total=len(items)),
        reply_markup=admin_list_kb(items, lang, 1, 1),
    )


@router.callback_query(AdminCB.filter(F.action == "edit"))
async def edit_callback(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    movie = await movies_q.get_by_id(session, callback_data.item_id)
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return
    await state.set_state(EditMovie.choose_field)
    await state.update_data(edit_movie_id=movie.id)
    await _send_item(callback, movie, lang, edit=True)
    await callback.answer()


@router.callback_query(
    StateFilter(EditMovie.choose_field),
    AdminCB.filter(F.action.startswith("editfield_")),
)
async def edit_field(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    field = callback_data.action.removeprefix("editfield_")
    data = await state.get_data()
    movie = await movies_q.get_by_id(session, data.get("edit_movie_id", 0))
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return

    await state.update_data(edit_field=field)
    await state.set_state(EditMovie.enter_value)

    if field == "is_premium":
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.ask_premium"), reply_markup=premium_choice_kb(lang)
            )
    elif field == "quality":
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.ask_quality"), reply_markup=quality_kb(lang)
            )
    elif field == "genres":
        genres = await genres_q.list_genres(session)
        selected = {genre.id for genre in movie.genres}
        await state.update_data(genres=sorted(selected))
        await state.set_state(EditMovie.choose_genres)
        await safe_edit(
            callback,
            t(lang, "admin.genres_hint"),
            genre_select_kb(genres, selected, lang),
        )
    elif field in {"poster", "video", "trailer"}:
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.edit_prompt_media"), reply_markup=cancel_kb(lang)
            )
    else:
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.edit_prompt"), reply_markup=cancel_kb(lang)
            )

    await callback.answer()


def _validate_edit_value(field: str, value: str) -> tuple[bool, object]:
    if field == "year":
        parsed = _parse_int(value)
        if parsed is None or not (1900 <= parsed <= 2100):
            return False, None
        return True, parsed
    if field == "duration":
        parsed = _parse_int(value)
        if parsed is None or not (1 <= parsed <= 1000):
            return False, None
        return True, parsed
    if field == "rating":
        parsed = _parse_float(value)
        if parsed is None or not (0 <= parsed <= 10):
            return False, None
        return True, parsed
    if field == "price":
        parsed = _parse_int(value)
        if parsed is None or parsed < 0:
            return False, None
        return True, parsed
    return True, value[:2000]


@router.message(EditMovie.enter_value, F.text)
async def edit_text_value(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    data = await state.get_data()
    field = data.get("edit_field", "")
    movie = await movies_q.get_by_id(session, data.get("edit_movie_id", 0))
    if movie is None:
        await state.clear()
        await message.answer(t(lang, "admin.movie_not_found"))
        return

    if field in {"poster", "video", "trailer"}:
        file_id = _file_id(message)
        if file_id is None:
            await message.answer(t(lang, "admin.edit_prompt_media"))
            return
        value: object = file_id
    else:
        ok, value = _validate_edit_value(field, _text(message))
        if not ok:
            await message.answer(t(lang, "admin.invalid_input"))
            return

    setattr(
        movie,
        {
            "poster": "poster_file_id",
            "video": "video_file_id",
            "trailer": "trailer_file_id",
        }.get(field, field),
        value,
    )
    await _audit(
        session,
        message,
        "movie_edit",
        code=movie.code,
        field=field,
    )
    await session.commit()
    await state.set_state(EditMovie.choose_field)
    await message.answer(t(lang, "admin.updated_ok"))
    await _send_item(message, movie, lang, edit=True)


@router.message(EditMovie.enter_value, F.video | F.document | F.photo)
async def edit_media_value(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    data = await state.get_data()
    field = data.get("edit_field", "")
    if field not in {"poster", "video", "trailer"}:
        await message.answer(t(lang, "admin.edit_prompt"))
        return
    movie = await movies_q.get_by_id(session, data.get("edit_movie_id", 0))
    if movie is None:
        await state.clear()
        await message.answer(t(lang, "admin.movie_not_found"))
        return

    file_id = _file_id(message)
    if file_id is None:
        await message.answer(t(lang, "admin.edit_prompt_media"))
        return

    setattr(
        movie,
        {
            "poster": "poster_file_id",
            "video": "video_file_id",
            "trailer": "trailer_file_id",
        }.get(field, field),
        file_id,
    )
    await session.commit()
    await state.set_state(EditMovie.choose_field)
    await message.answer(t(lang, "admin.updated_ok"))
    await _send_item(message, movie, lang, edit=True)


# ------------------------------------------------------------------
#  O'chirish
# ------------------------------------------------------------------
@router.message(StateFilter(None), F.text.in_(admin_texts("delete_movie")))
async def delete_start(message: Message, state: FSMContext, lang) -> None:
    await state.clear()
    await state.set_state(DeleteMovie.enter_code)
    await message.answer(
        t(lang, "admin.delete_ask_code"), reply_markup=cancel_kb(lang)
    )


@router.message(DeleteMovie.enter_code, F.text)
async def delete_enter_code(
    message: Message, session: AsyncSession, state: FSMContext, lang
) -> None:
    code = _text(message)
    movie = await movies_q.get_by_code(session, code)
    if movie is None:
        await message.answer(t(lang, "admin.movie_not_found"))
        return
    await state.clear()
    await message.answer(
        t(lang, "admin.delete_confirm", title=escape(movie.title)),
        reply_markup=delete_confirm_kb(movie, lang),
    )


@router.callback_query(AdminCB.filter(F.action == "delete"))
async def delete_callback(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    lang,
) -> None:
    movie = await movies_q.get_by_id(session, callback_data.item_id)
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return
    if callback.message is not None:
        await callback.message.answer(
            t(lang, "admin.delete_confirm", title=escape(movie.title)),
            reply_markup=delete_confirm_kb(movie, lang),
        )
    await callback.answer()


@router.callback_query(ConfirmCB.filter(F.action == "delete_movie"))
async def delete_movie(
    callback: CallbackQuery,
    callback_data: ConfirmCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    movie = await movies_q.get_by_id(session, callback_data.item_id)
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return
    await _audit(
        session,
        callback,
        "movie_delete",
        code=movie.code,
        title=movie.title,
    )
    await movies_q.delete_movie(session, movie)
    await session.commit()
    await state.clear()
    if callback.message is not None:
        await callback.message.answer(
            t(lang, "admin.deleted"), reply_markup=admin_menu_kb(lang)
        )
    await callback.answer()


# ------------------------------------------------------------------
#  Qismlar (episodes)
# ------------------------------------------------------------------
@router.callback_query(AdminCB.filter(F.action == "episodes"))
async def episodes_callback(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    lang,
) -> None:
    movie = await movies_q.get_by_id(session, callback_data.item_id)
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return

    episodes = await episodes_q.list_episodes(session, movie.id)
    text = t(lang, "admin.episodes_title", title=escape(movie.title))
    if not episodes:
        text += "\n\n" + t(lang, "admin.no_episodes")
    the_kb = episodes_admin_kb(movie, episodes, lang)
    await safe_edit(callback, text, the_kb)
    await callback.answer()


@router.callback_query(AdminCB.filter(F.action == "episode_view"))
async def episode_view_callback(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    lang,
) -> None:
    episode = await episodes_q.get_episode(session, callback_data.item_id)
    if episode is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    movie = await movies_q.get_by_id(session, episode.movie_id)
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return

    title = f" — {escape(episode.title)}" if episode.title else ""
    text = (
        f"📺 <b>{escape(movie.title)}</b>\n"
        f"{episode.season}x{episode.episode_num}{title}\n"
        f"👁 {fmt_number(episode.views)}"
    )
    await safe_edit(callback, text, episode_view_kb(movie, episode, lang))
    await callback.answer()


@router.callback_query(ConfirmCB.filter(F.action == "delete_episode"))
async def delete_episode(
    callback: CallbackQuery,
    callback_data: ConfirmCB,
    session: AsyncSession,
    lang,
) -> None:
    episode = await episodes_q.get_episode(session, callback_data.item_id)
    if episode is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    movie_id = episode.movie_id
    await _audit(
        session,
        callback,
        "episode_delete",
        movie_id=movie_id,
        season=episode.season,
        episode=episode.episode_num,
    )
    await episodes_q.delete_episode(session, episode)
    await session.commit()

    movie = await movies_q.get_by_id(session, movie_id)
    episodes = await episodes_q.list_episodes(session, movie_id)
    text = t(lang, "admin.episodes_title", title=escape(movie.title if movie else "—"))
    if not episodes:
        text += "\n\n" + t(lang, "admin.no_episodes")
    await safe_edit(callback, text, episodes_admin_kb(movie, episodes, lang))
    await callback.answer(t(lang, "common.deleted"))


@router.callback_query(AdminCB.filter(F.action == "add_episode"))
async def add_episode_start(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    movie = await movies_q.get_by_id(session, callback_data.item_id)
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return
    seasons = await episodes_q.list_seasons(session, movie.id)
    season = seasons[-1] if seasons else 1
    await state.clear()
    await state.set_state(AddEpisode.season)
    await state.update_data(movie_id=movie.id, season=season)
    if callback.message is not None:
        await callback.message.answer(
            t(lang, "admin.ask_season"), reply_markup=cancel_kb(lang)
        )
    await callback.answer()


@router.message(AddEpisode.season, F.text)
async def add_episode_season(
    message: Message, state: FSMContext, lang
) -> None:
    season = _parse_int(_text(message))
    if season is None or not (1 <= season <= 100):
        await message.answer(t(lang, "admin.invalid_number"))
        return
    await state.update_data(season=season)
    await state.set_state(AddEpisode.number)
    await message.answer(t(lang, "admin.ask_episode_num"))


@router.message(AddEpisode.number, F.text)
async def add_episode_number(
    message: Message, session: AsyncSession, state: FSMContext, lang
) -> None:
    number = _parse_int(_text(message))
    if number is None or number < 1:
        await message.answer(t(lang, "admin.invalid_number"))
        return
    data = await state.get_data()
    movie_id = data.get("movie_id")
    existing = await episodes_q.list_episodes(
        session, int(movie_id), season=int(data.get("season", 1))
    )
    if any(ep.episode_num == number for ep in existing):
        await message.answer(t(lang, "admin.invalid_number"))
        return
    await state.update_data(episode_num=number)
    await state.set_state(AddEpisode.title)
    await message.answer(
        t(lang, "admin.ask_episode_title"), reply_markup=skip_cancel_kb(lang)
    )


@router.message(AddEpisode.title, F.text)
async def add_episode_title(message: Message, state: FSMContext, lang) -> None:
    await state.update_data(episode_title=_optional_text(message))
    await state.set_state(AddEpisode.video)
    await message.answer(
        t(lang, "admin.ask_episode_video"), reply_markup=cancel_kb(lang)
    )


@router.message(AddEpisode.video, F.video | F.document | F.text)
async def add_episode_video(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    file_id = _file_id(message)
    if file_id is None:
        await message.answer(t(lang, "admin.video_required"))
        return

    data = await state.get_data()
    try:
        await episodes_q.add_episode(
            session,
            movie_id=int(data["movie_id"]),
            season=int(data.get("season", 1)),
            episode_num=int(data.get("episode_num", 1)),
            video_file_id=file_id,
            title=data.get("episode_title"),
        )
        await _audit(
            session,
            message,
            "episode_add",
            movie_id=int(data["movie_id"]),
            season=int(data.get("season", 1)),
            episode=int(data.get("episode_num", 1)),
        )
        await session.commit()
    except Exception:
        await session.rollback()
        await message.answer(t(lang, "admin.invalid_input"))
        return

    await state.set_state(AddEpisode.more)
    await message.answer(
        t(lang, "admin.episode_added") + "\n\n" + t(lang, "admin.ask_more"),
        reply_markup=more_episodes_kb(lang),
    )


@router.callback_query(
    StateFilter(AddEpisode.more),
    AdminCB.filter(F.action.in_({"more_yes", "more_no"})),
)
async def add_episode_more(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    data = await state.get_data()
    if callback_data.action == "more_yes":
        await state.set_state(AddEpisode.number)
        if callback.message is not None:
            await callback.message.answer(
                t(lang, "admin.ask_episode_num"), reply_markup=cancel_kb(lang)
            )
        await callback.answer()
        return

    movie_id = int(data.get("movie_id", 0))
    movie = await movies_q.get_by_id(session, movie_id)
    await state.clear()
    if movie is None:
        await _back_to_panel(callback, lang)
        return
    episodes = await episodes_q.list_episodes(session, movie.id)
    if callback.message is not None:
        text = t(lang, "admin.episodes_title", title=escape(movie.title))
        if not episodes:
            text += "\n\n" + t(lang, "admin.no_episodes")
        await callback.message.answer(
            text, reply_markup=episodes_admin_kb(movie, episodes, lang)
        )
    await callback.answer()


# ------------------------------------------------------------------
#  Statistika
# ------------------------------------------------------------------
@router.message(StateFilter(None), F.text.in_(admin_texts("stats")))
async def stats_message(message: Message, session: AsyncSession, lang) -> None:
    await message.answer(
        await _formatted_stats(session, lang), reply_markup=stats_kb(lang)
    )


@router.callback_query(AdminCB.filter(F.action == "stats"))
async def stats_callback(
    callback: CallbackQuery, session: AsyncSession, lang
) -> None:
    await safe_edit(callback, await _formatted_stats(session, lang), stats_kb(lang))
    await callback.answer(t(lang, "admin.stats_updated"))


# ------------------------------------------------------------------
#  Post kanallarga joylash
# ------------------------------------------------------------------
def _post_error_text(error: str | None, lang) -> str:
    key = (
        "admin.post_error_forbidden"
        if error == posting.ERROR_FORBIDDEN
        else "admin.post_error_generic"
    )
    return t(lang, key)


def _post_result_text(result: posting.PostResult, lang) -> str:
    lines = [
        t(lang, "admin.post_done", sent=result.sent, failed=result.failed)
    ]
    for item in result.results:
        if item.ok:
            lines.append(t(lang, "admin.post_line_ok", title=escape(item.title)))
        else:
            lines.append(
                t(
                    lang,
                    "admin.post_line_fail",
                    title=escape(item.title),
                    error=_post_error_text(item.error, lang),
                )
            )
    return "\n".join(lines)


async def _run_post(
    target: Message | CallbackQuery,
    session: AsyncSession,
    bot: Bot,
    movie: Movie,
    lang,
    bot_username: str,
) -> posting.PostResult:
    result = await posting.post_movie(
        bot, session, movie, lang=lang, bot_username=bot_username
    )
    await _audit(
        session,
        target,
        "post_movie",
        code=movie.code,
        title=movie.title,
        sent=result.sent,
        failed=result.failed,
    )
    await session.commit()
    return result


@router.callback_query(AdminCB.filter(F.action == "post"))
async def post_movie_callback(
    callback: CallbackQuery,
    callback_data: AdminCB,
    session: AsyncSession,
    bot: Bot,
    lang,
    bot_username: str = "",
) -> None:
    movie = await movies_q.get_by_id(session, callback_data.item_id)
    if movie is None:
        await callback.answer(t(lang, "admin.movie_not_found"), show_alert=True)
        return

    await callback.answer(t(lang, "admin.broadcast_started"))
    result = await _run_post(callback, session, bot, movie, lang, bot_username)
    text = (
        t(lang, "admin.post_no_channels")
        if result.no_channels
        else _post_result_text(result, lang)
    )
    if callback.message is not None:
        await callback.message.answer(text, reply_markup=post_result_kb(movie, lang))


@router.message(StateFilter(None), F.text.in_(admin_texts("post")))
async def post_start(message: Message, state: FSMContext, lang) -> None:
    await state.clear()
    await state.set_state(PostMovie.enter_code)
    await message.answer(
        t(lang, "admin.post_prompt"), reply_markup=cancel_kb(lang)
    )


@router.message(PostMovie.enter_code, F.text)
async def post_enter_code(
    message: Message,
    session: AsyncSession,
    bot: Bot,
    state: FSMContext,
    lang,
    bot_username: str = "",
) -> None:
    query = _text(message)
    movie = await movies_q.get_by_code(session, query)
    if movie is None:
        found = await movies_q.search_movies(session, query=query, limit=1)
        movie = found[0] if found else None
    if movie is None:
        await message.answer(t(lang, "admin.post_not_found"))
        return

    result = await _run_post(message, session, bot, movie, lang, bot_username)
    await state.clear()
    if result.no_channels:
        await message.answer(
            t(lang, "admin.post_no_channels"), reply_markup=admin_menu_kb(lang)
        )
        return
    await message.answer(
        _post_result_text(result, lang),
        reply_markup=post_result_kb(movie, lang),
    )


# ------------------------------------------------------------------
#  Broadcast (ommaviy xabar)
# ------------------------------------------------------------------
@router.message(StateFilter(None), F.text.in_(admin_texts("broadcast")))
async def broadcast_start(
    message: Message, state: FSMContext, lang
) -> None:
    await state.clear()
    await state.set_state(Broadcast.message)
    await message.answer(
        t(lang, "admin.broadcast_prompt")
        + "\n\n"
        + t(lang, "admin.broadcast_hint"),
        reply_markup=cancel_kb(lang),
    )


@router.message(Broadcast.message)
async def broadcast_preview(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    count = await users_q.count_active_users(session)
    if count == 0:
        await state.clear()
        await message.answer(
            t(lang, "admin.broadcast_empty"), reply_markup=admin_menu_kb(lang)
        )
        return

    await state.update_data(
        broadcast_chat_id=message.chat.id,
        broadcast_message_id=message.message_id,
        broadcast_count=count,
    )
    await state.set_state(Broadcast.confirm)
    await message.answer(
        t(lang, "admin.broadcast_confirm", count=fmt_number(count)),
        reply_markup=broadcast_confirm_kb(count, lang),
    )


@router.callback_query(ConfirmCB.filter(F.action == "broadcast_cancel"))
async def broadcast_cancel(
    callback: CallbackQuery, state: FSMContext, lang
) -> None:
    await state.clear()
    if callback.message is not None:
        await callback.message.answer(
            t(lang, "admin.broadcast_canceled"), reply_markup=admin_menu_kb(lang)
        )
    await callback.answer()


@router.callback_query(ConfirmCB.filter(F.action == "broadcast_send"))
async def broadcast_send(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    bot: Bot,
    lang,
) -> None:
    data = await state.get_data()
    from_chat_id = data.get("broadcast_chat_id")
    message_id = data.get("broadcast_message_id")
    if not from_chat_id or not message_id:
        await state.clear()
        await callback.answer(t(lang, "errors.generic"), show_alert=True)
        await _back_to_panel(callback, lang)
        return

    total = await users_q.count_active_users(session)
    if total == 0:
        await state.clear()
        await callback.answer(t(lang, "admin.broadcast_empty"), show_alert=True)
        await _back_to_panel(callback, lang)
        return

    await callback.answer(t(lang, "admin.broadcast_started"))
    progress_message = None
    if callback.message is not None:
        progress_message = await callback.message.answer(
            t(lang, "admin.broadcast_progress", done=0, total=fmt_number(total))
        )

    sent = 0
    failed = 0
    blocked = 0
    done = 0

    async for tg_id in users_q.iter_user_ids(session):
        for attempt in range(2):
            try:
                await bot.copy_message(
                    chat_id=tg_id,
                    from_chat_id=int(from_chat_id),
                    message_id=int(message_id),
                )
                sent += 1
                break
            except TelegramRetryAfter as error:
                if attempt == 0:
                    await asyncio.sleep(error.retry_after + 1)
                    continue
                failed += 1
            except TelegramForbiddenError:
                failed += 1
                blocked += 1
                await users_q.set_blocked_by_tg_id(session, tg_id, True)
                break
            except TelegramBadRequest:
                failed += 1
                break
            except Exception:
                failed += 1
                break

        done += 1
        if progress_message is not None and done % 100 == 0:
            try:
                await progress_message.edit_text(
                    t(
                        lang,
                        "admin.broadcast_progress",
                        done=fmt_number(done),
                        total=fmt_number(total),
                    )
                )
            except Exception:
                pass
        await asyncio.sleep(0.03 if done % 30 else 0.3)

    await session.commit()
    await state.clear()
    await _audit(
        session, callback, "broadcast", sent=sent, failed=failed, blocked=blocked
    )
    await session.commit()

    text = t(
        lang,
        "admin.broadcast_done",
        sent=fmt_number(sent),
        failed=fmt_number(failed),
    )
    if blocked:
        text += "\n" + t(
            lang, "admin.broadcast_blocked", count=fmt_number(blocked)
        )

    if progress_message is not None:
        try:
            await progress_message.edit_text(text)
        except Exception:
            if callback.message is not None:
                await callback.message.answer(text)
    elif callback.message is not None:
        await callback.message.answer(text)

    if callback.message is not None:
        await callback.message.answer(
            t(lang, "admin.panel_title"), reply_markup=admin_menu_kb(lang)
        )
