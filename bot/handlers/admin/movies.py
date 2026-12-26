"""Admin movie creation, editing, deletion and public-channel posting."""

from __future__ import annotations

import logging
from html import escape

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import MovieKind, User
from bot.database.queries import movies as movies_q
from bot.database.queries import settings as settings_q
from bot.database.queries import sponsors as sponsors_q
from bot.filters.access import IsAdmin
from bot.handlers.admin.common import edit_admin_movie, send_admin_movie
from bot.handlers.common import safe_edit_text
from bot.keyboards.admin import (
    add_confirm_keyboard,
    delete_confirm_keyboard,
    edit_fields_keyboard,
    kind_keyboard,
    vip_keyboard,
)
from bot.services.media import MediaStorageError, cache_media
from bot.services.posting import post_movie
from bot.states.admin import AddMovie, EditMovie
from bot.utils.formatting import html, quality_from_key, quality_key

logger = logging.getLogger(__name__)
router = Router(name="admin-movies")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


def _skip(text: str | None) -> bool:
    return (text or "").strip().lower() in {"/skip", "skip", "-", "none"}


def _cancel_markup() -> InlineKeyboardMarkup:
    from aiogram.types import InlineKeyboardButton

    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adm:cancel")]]
    )


async def _prompt(callback: CallbackQuery, text: str) -> None:
    await safe_edit_text(callback, text, _cancel_markup())


async def start_add_movie(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddMovie.title)
    await state.update_data(
        title=None,
        original_title=None,
        year=None,
        country=None,
        genres=[],
        rating=0.0,
        description="",
        kind="movie",
        is_vip=False,
        poster_file_id=None,
        q480=None,
        q720=None,
        q1080=None,
    )
    await callback.answer()
    await _prompt(
        callback,
        "<b>➕ Kino qo‘shish — Nomi</b>\n\n"
        "Kino nomini yuboring.\n"
        "Istalgan vaqtda /cancel buyrug‘i bilan bekor qiling.",
    )


@router.callback_query(F.data == "admin:add")
async def add_movie_entry(callback: CallbackQuery, state: FSMContext) -> None:
    await start_add_movie(callback, state)


@router.message(AddMovie.title, F.text)
async def add_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not title or len(title) > 255:
        await message.answer("Nom 1–255 ta belgidan iborat bo‘lishi kerak. Qayta urinib ko‘ring.")
        return
    await state.update_data(title=title)
    await state.set_state(AddMovie.original_title)
    await message.answer(
        "<b>Asl nomi</b>\n\nAsl nomini yuboring yoki /skip buyrug‘ini kiriting.", reply_markup=_cancel_markup()
    )


@router.message(AddMovie.original_title, F.text)
async def add_original_title(message: Message, state: FSMContext) -> None:
    value = None if _skip(message.text) else (message.text or "").strip()[:255]
    await state.update_data(original_title=value)
    await state.set_state(AddMovie.year)
    await message.answer("<b>Yili</b>\n\nChiqarilgan yilini yuboring (masalan, 2026) yoki /skip buyrug‘ini kiriting.")


@router.message(AddMovie.year, F.text)
async def add_year(message: Message, state: FSMContext) -> None:
    if _skip(message.text):
        year = None
    else:
        try:
            year = int((message.text or "").strip())
        except ValueError:
            await message.answer("1880–2100 oralig‘idagi yilni yuboring yoki /skip buyrug‘ini kiriting.")
            return
        if not 1880 <= year <= 2100:
            await message.answer("Yil 1880 dan 2100 gacha bo‘lishi kerak.")
            return
    await state.update_data(year=year)
    await state.set_state(AddMovie.country)
    await message.answer("<b>Mamlakat</b>\n\nMamlakatni yuboring yoki /skip buyrug‘ini kiriting.")


@router.message(AddMovie.country, F.text)
async def add_country(message: Message, state: FSMContext) -> None:
    country = None if _skip(message.text) else (message.text or "").strip()[:100]
    await state.update_data(country=country)
    await state.set_state(AddMovie.genres)
    await message.answer(
        "<b>Janrlar</b>\n\nJanrlarni vergul bilan ajratib yuboring (Jangari, Drama) yoki /skip buyrug‘ini kiriting."
    )


@router.message(AddMovie.genres, F.text)
async def add_genres(message: Message, state: FSMContext) -> None:
    if _skip(message.text):
        genres: list[str] = []
    else:
        genres = [
            part.strip()[:64]
            for part in (message.text or "").split(",")
            if part.strip()
        ][:10]
    await state.update_data(genres=genres)
    await state.set_state(AddMovie.rating)
    await message.answer("<b>Reyting</b>\n\n0 dan 10 gacha reyting yuboring yoki /skip buyrug‘ini kiriting.")


@router.message(AddMovie.rating, F.text)
async def add_rating(message: Message, state: FSMContext) -> None:
    if _skip(message.text):
        rating = 0.0
    else:
        try:
            rating = float((message.text or "").replace(",", "."))
        except ValueError:
            await message.answer("0 dan 10 gacha son yuboring.")
            return
        if not 0 <= rating <= 10:
            await message.answer("Reyting 0 dan 10 gacha bo‘lishi kerak.")
            return
    await state.update_data(rating=rating)
    await state.set_state(AddMovie.description)
    await message.answer(
        "<b>Tavsif</b>\n\nQisqacha mazmunini yuboring yoki /skip buyrug‘ini kiriting.", reply_markup=_cancel_markup()
    )


@router.message(AddMovie.description, F.text)
async def add_description(message: Message, state: FSMContext) -> None:
    description = "" if _skip(message.text) else (message.text or "").strip()[:4000]
    await state.update_data(description=description)
    await state.set_state(AddMovie.kind)
    await message.answer(
        "<b>Turi</b>\n\nBu alohida kinomi yoki serialmi?",
        reply_markup=kind_keyboard(),
    )


@router.callback_query(StateFilter(AddMovie.kind), F.data.startswith("adm:kind:"))
async def add_kind(callback: CallbackQuery, state: FSMContext) -> None:
    kind = "series" if callback.data.endswith(":series") else "movie"
    await state.update_data(kind=kind)
    await state.set_state(AddMovie.vip)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>VIP kirish huquqi</b>\n\nBu kino faqat VIP foydalanuvchilar uchun bo‘lsinmi?",
        vip_keyboard(),
    )


@router.callback_query(StateFilter(AddMovie.vip), F.data.startswith("adm:vip:"))
async def add_vip(callback: CallbackQuery, state: FSMContext) -> None:
    is_vip = callback.data.endswith(":yes")
    await state.update_data(is_vip=is_vip)
    await state.set_state(AddMovie.poster)
    await callback.answer()
    await _prompt(
        callback,
        "<b>Afisha</b>\n\nAfisha rasmini yuboring yoki /skip buyrug‘ini kiriting.\n"
        "Rasmlar tez yuborilishi uchun yopiq saqlash kanaliga nusxalanadi.",
    )


@router.message(AddMovie.poster)
async def add_poster(message: Message, state: FSMContext) -> None:
    if message.text and _skip(message.text):
        await state.update_data(poster_file_id=None)
        await _after_poster(message, state)
        return
    if not message.photo:
        await message.answer("Rasm yuboring yoki /skip buyrug‘ini kiriting.")
        return
    try:
        cached = await cache_media(message.bot, message)
    except MediaStorageError as error:
        await message.answer(f"⚠️ {error}")
        return
    await state.update_data(poster_file_id=cached.file_id)
    await _after_poster(message, state)


async def _after_poster(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if data.get("kind") == "series":
        await state.set_state(AddMovie.confirm)
        await message.answer(await _summary(state), reply_markup=add_confirm_keyboard())
    else:
        await state.set_state(AddMovie.q480)
        await message.answer(
            "<b>480p fayl</b>\n\nVideo yoki hujjatni yuboring yoxud /skip buyrug‘ini kiriting.\n"
            "Kamida bitta sifatdagi video kerak."
        )


@router.message(AddMovie.q480)
async def add_q480(message: Message, state: FSMContext) -> None:
    await _quality_step(message, state, "q480", "480p", AddMovie.q720, "720p")


@router.message(AddMovie.q720)
async def add_q720(message: Message, state: FSMContext) -> None:
    await _quality_step(message, state, "q720", "720p", AddMovie.q1080, "1080p")


@router.message(AddMovie.q1080)
async def add_q1080(message: Message, state: FSMContext) -> None:
    ok = await _quality_step(
        message, state, "q1080", "1080p", AddMovie.confirm, None
    )
    if not ok:
        return
    data = await state.get_data()
    if not any(data.get(key) for key in ("q480", "q720", "q1080")):
        await state.set_state(AddMovie.q480)
        await message.answer(
            "⚠️ Kamida bitta sifatdagi video kerak.\n\n"
            "480p faylni yuboring yoki /skip dan keyin boshqa sifatdagi faylni yuboring."
        )
        return
    await state.set_state(AddMovie.confirm)
    await message.answer(await _summary(state), reply_markup=add_confirm_keyboard())


async def _quality_step(
    message: Message,
    state: FSMContext,
    key: str,
    label: str,
    next_state,
    next_label: str | None,
) -> bool:
    if message.text and _skip(message.text):
        await state.update_data(**{key: None})
    else:
        if not (message.video or message.document):
            await message.answer(f"Video yoki hujjatni quyidagi sifatda yuboring: {label} yoki /skip buyrug‘ini kiriting.")
            return False
        try:
            cached = await cache_media(message.bot, message)
        except MediaStorageError as error:
            await message.answer(f"⚠️ {error}")
            return False
        await state.update_data(**{key: cached.file_id})

    if next_label and next_state is not None:
        await state.set_state(next_state)
        await message.answer(f"<b>{next_label} fayl</b>\n\nFaylni yuboring yoki /skip buyrug‘ini kiriting.")
    return True


async def _summary(state: FSMContext) -> str:
    data = await state.get_data()
    genres = ", ".join(data.get("genres") or []) or "—"
    qualities = [
        label
        for key, label in (("q480", "480p"), ("q720", "720p"), ("q1080", "1080p"))
        if data.get(key)
    ]
    return (
        "<b>✅ Yangi kinoni tasdiqlash</b>\n\n"
        f"<b>{html(data.get('title'))}</b>\n"
        f"Asl nomi: {html(data.get('original_title') or '—')}\n"
        f"Yili: {data.get('year') or '—'} · Mamlakati: {html(data.get('country') or '—')}\n"
        f"Janrlari: {html(genres)}\n"
        f"Reytingi: {data.get('rating') or 0:.1f} · Turi: {'Serial' if data.get('kind') == 'series' else 'Kino'}\n"
        f"VIP: {'ha 🔒' if data.get('is_vip') else 'yo‘q'}\n"
        f"Afisha: {'ha' if data.get('poster_file_id') else 'yo‘q'}\n"
        f"Sifatlar: {', '.join(qualities) or 'yo‘q (serial)'}\n"
        f"Tavsif: {html((data.get('description') or '—')[:300])}"
    )


@router.callback_query(StateFilter(AddMovie.confirm), F.data == "adm:save_movie")
async def save_movie(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    user: User,
    is_owner: bool = False,
) -> None:
    data = await state.get_data()
    title = (data.get("title") or "").strip()
    if not title:
        await callback.answer("Nom kiritilmagan.", show_alert=True)
        return
    genres = await movies_q.resolve_genres(session, data.get("genres") or [])
    movie = await movies_q.create(
        session,
        title=title,
        original_title=data.get("original_title"),
        description=data.get("description") or "",
        year=data.get("year"),
        country=data.get("country"),
        rating=float(data.get("rating") or 0),
        kind=MovieKind(data.get("kind") or "movie"),
        poster_file_id=data.get("poster_file_id"),
        file_480=data.get("q480"),
        file_720=data.get("q720"),
        file_1080=data.get("q1080"),
        is_vip=bool(data.get("is_vip")),
        is_active=True,
        created_by=user.id,
        genres=genres,
    )
    await session.flush()
    await state.clear()
    detail = await movies_q.get_detail(session, movie.id) or movie

    post_errors: list[str] = []
    if await settings_q.get_bool(session, "auto_post", False):
        channels = await sponsors_q.list_post_channels(session)
        if channels:
            _, post_errors = await post_movie(
                callback.bot,
                session,
                detail,
                getattr(callback.bot, "username", "") or "",
            )

    await callback.answer(f"✅ Kino #{movie.id} yaratildi.")
    await send_admin_movie(
        callback.bot,
        session,
        movie.id,
        user.id,
        is_owner=is_owner,
    )
    if post_errors:
        await callback.bot.send_message(
            user.id,
            "⚠️ Avtomatik joylashdagi muammolar:\n" + "\n".join(f"• {error}" for error in post_errors[:10]),
        )


@router.callback_query(F.data.startswith("adm:edit:"))
async def edit_movie_entry(
    callback: CallbackQuery, session: AsyncSession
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
    await callback.answer()
    await safe_edit_text(
        callback,
        f"<b>✏️ Tahrirlash: #{movie.id} {html(movie.title)}</b>\n\nTahrirlash uchun maydonni tanlang.",
        edit_fields_keyboard(movie),
    )


@router.callback_query(F.data.startswith("adm:editf:"))
async def edit_field(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext
) -> None:
    try:
        _, _, raw_id, field = callback.data.split(":", 3)
        movie_id = int(raw_id)
    except (ValueError, IndexError):
        await callback.answer("Maydon noto‘g‘ri.", show_alert=True)
        return
    allowed = {"title", "year", "country", "genres", "rating", "description", "poster"}
    if field not in allowed:
        await callback.answer("Maydon noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await callback.answer("Kino topilmadi.", show_alert=True)
        return

    await state.set_state(EditMovie.value)
    await state.update_data(movie_id=movie.id, field=field)
    prompts = {
        "title": "Yangi nomni yuboring.",
        "year": "Yangi yilni yuboring yoki olib tashlash uchun /skip buyrug‘ini kiriting.",
        "country": "Yangi mamlakatni yuboring yoki olib tashlash uchun /skip buyrug‘ini kiriting.",
        "genres": "Janrlarni vergul bilan ajratib yuboring yoki tozalash uchun /skip buyrug‘ini kiriting.",
        "rating": "0 dan 10 gacha reyting yuboring.",
        "description": "Yangi tavsifni yuboring yoki tozalash uchun /skip buyrug‘ini kiriting.",
        "poster": "Yangi afishani yuboring yoki olib tashlash uchun /skip buyrug‘ini kiriting.",
    }
    await callback.answer()
    await _prompt(callback, f"<b>✏️ Tahrirlash: {field}</b>\n\n{prompts[field]}")


@router.message(EditMovie.value)
async def save_edited_field(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    user: User,
    is_owner: bool = False,
) -> None:
    data = await state.get_data()
    movie_id = data.get("movie_id")
    field = data.get("field")
    movie = await movies_q.get_detail(session, int(movie_id)) if movie_id else None
    if movie is None or not field:
        await state.clear()
        await message.answer("Bu kino endi mavjud emas.")
        return

    text = (message.text or "").strip()
    try:
        if field == "poster":
            if text and _skip(text):
                movie.poster_file_id = None
            elif message.photo:
                cached = await cache_media(message.bot, message)
                movie.poster_file_id = cached.file_id
            else:
                await message.answer("Afisha rasmini yuboring yoki /skip buyrug‘ini kiriting.")
                return
        elif field == "title":
            if not text or len(text) > 255:
                await message.answer("Nom 1–255 ta belgidan iborat bo‘lishi kerak.")
                return
            movie.title = text
        elif field == "year":
            if _skip(text):
                movie.year = None
            else:
                year = int(text)
                if not 1880 <= year <= 2100:
                    raise ValueError
                movie.year = year
        elif field == "country":
            movie.country = None if _skip(text) else text[:100]
        elif field == "genres":
            names = [] if _skip(text) else [p.strip() for p in text.split(",") if p.strip()]
            await movies_q.set_genres(
                session, movie, await movies_q.resolve_genres(session, names)
            )
            movie = await movies_q.get_detail(session, movie.id) or movie
        elif field == "rating":
            rating = float(text.replace(",", "."))
            if not 0 <= rating <= 10:
                raise ValueError
            movie.rating = rating
        elif field == "description":
            movie.description = "" if _skip(text) else text[:4000]
    except (ValueError, MediaStorageError):
        await message.answer("Qiymat noto‘g‘ri. Qayta urinib ko‘ring yoki /cancel buyrug‘ini kiriting.")
        return

    await session.flush()
    await state.clear()
    await send_admin_movie(
        message.bot, session, movie.id, user.id, is_owner=is_owner
    )


@router.callback_query(F.data.startswith("adm:togglevip:"))
async def toggle_vip(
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
    movie.is_vip = not movie.is_vip
    await session.flush()
    await callback.answer("VIP " + ('yoqilgan' if movie.is_vip else 'o‘chirilgan'))
    await edit_admin_movie(callback, session, movie.id, is_owner=is_owner)


@router.callback_query(F.data.startswith("adm:toggleactive:"))
async def toggle_active(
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
    movie.is_active = not movie.is_active
    await session.flush()
    await callback.answer("Kino " + ('e’lon qilindi' if movie.is_active else 'yashirildi'))
    await edit_admin_movie(callback, session, movie.id, is_owner=is_owner)


@router.callback_query(F.data.startswith("adm:mfq:"))
async def replace_movie_quality_entry(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext
) -> None:
    try:
        _, _, raw_id, raw_quality = callback.data.split(":")
        movie_id = int(raw_id)
        quality = quality_from_key(raw_quality)
    except (ValueError, IndexError):
        await callback.answer("Video sifati noto‘g‘ri.", show_alert=True)
        return
    if quality is None:
        await callback.answer("Video sifati noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await callback.answer("Kino topilmadi.", show_alert=True)
        return
    await state.set_state(EditMovie.replace_quality)
    await state.update_data(movie_id=movie.id, quality=quality)
    await callback.answer()
    await _prompt(
        callback,
        f"<b>🎞 Almashtirish: {quality}</b>\n\n"
        "Video yoki hujjat yuboring yoxud shu sifatni o‘chirish uchun /skip buyrug‘ini kiriting.",
    )


@router.message(EditMovie.replace_quality)
async def replace_movie_quality_save(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    user: User,
    is_owner: bool = False,
) -> None:
    data = await state.get_data()
    movie = (
        await movies_q.get_detail(session, int(data["movie_id"]))
        if data.get("movie_id")
        else None
    )
    quality = data.get("quality")
    if movie is None or quality not in {"480p", "720p", "1080p"}:
        await state.clear()
        await message.answer("Bu kino endi mavjud emas.")
        return

    field = "file_" + quality_key(quality)
    if message.text and _skip(message.text):
        setattr(movie, field, None)
    elif message.video or message.document:
        try:
            cached = await cache_media(message.bot, message)
        except MediaStorageError as error:
            await message.answer(f"⚠️ {error}")
            return
        setattr(movie, field, cached.file_id)
    else:
        await message.answer("Video yoki hujjat yuboring yoxud /skip buyrug‘ini kiriting.")
        return

    await session.flush()
    await state.clear()
    await send_admin_movie(
        message.bot, session, movie.id, user.id, is_owner=is_owner
    )


@router.callback_query(F.data.startswith("adm:del:"))
async def delete_movie_confirm(
    callback: CallbackQuery, session: AsyncSession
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
    await callback.answer()
    await safe_edit_text(
        callback,
        f"<b>🗑 O‘chirish #{movie.id} {html(movie.title)}?</b>\n\n"
        "Barcha qismlar, sevimlilar va tarixdagi tegishli yozuvlar ham o‘chiriladi.",
        delete_confirm_keyboard(movie),
    )


@router.callback_query(F.data.startswith("adm:delok:"))
async def delete_movie(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    is_owner: bool = False,
) -> None:
    try:
        movie_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Kino kodi noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await callback.answer("Allaqachon o‘chirilgan.", show_alert=True)
        return
    title = movie.title
    await movies_q.delete(session, movie)
    await state.clear()
    await callback.answer(f"O‘chirildi: {title}.")
    from bot.keyboards.admin import admin_panel_keyboard

    await safe_edit_text(
        callback,
        "<b>🛠 Admin paneli</b>\n\nKino o‘chirildi.",
        admin_panel_keyboard(is_owner),
    )


@router.callback_query(F.data.startswith("adm:post:"))
async def post_to_channels(
    callback: CallbackQuery, session: AsyncSession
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
    channels = await sponsors_q.list_post_channels(session)
    if not channels:
        await callback.answer(
            "Faol post kanallari yo‘q. Bot egasidan kanal qo‘shishni so‘rang.", show_alert=True
        )
        return
    sent, errors = await post_movie(
        callback.bot,
        session,
        movie,
        getattr(callback.bot, "username", "") or "",
    )
    await callback.answer(f"Joylandi: {sent} ta kanalga.")
    if errors:
        await callback.bot.send_message(
            callback.from_user.id,
            "⚠️ Joylashdagi xatolar:\n" + "\n".join(f"• {escape(error)}" for error in errors[:10]),
        )
