"""Admin episode creation, reply-to-media import, and editing."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Episode, User
from bot.database.queries import episodes as episodes_q
from bot.database.queries import movies as movies_q
from bot.filters.access import IsAdmin
from bot.handlers.admin.common import send_admin_movie
from bot.handlers.common import safe_edit_text
from bot.keyboards.admin import episode_add_confirm_keyboard, episode_admin_keyboard, episode_delete_keyboard
from bot.services.media import MediaStorageError, cache_media
from bot.states.admin import AddEpisode, EditEpisode
from bot.utils.formatting import html, quality_from_key, quality_key
from bot.utils.pagination import page_info

logger = logging.getLogger(__name__)
router = Router(name="admin-episodes")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

PER_PAGE = 10


def _cancel_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adm:cancel")]]
    )


def _skip(text: str | None) -> bool:
    return (text or "").strip().lower() in {"/skip", "skip", "-", "none"}


async def _prompt(callback: CallbackQuery, text: str) -> None:
    await safe_edit_text(callback, text, _cancel_markup())


async def _episode_text(episode: Episode) -> str:
    files = []
    for quality in ("480p", "720p", "1080p"):
        from bot.utils.formatting import file_for_episode_quality

        files.append(f"{quality}: {'✅' if file_for_episode_quality(episode, quality) else '—'}")
    return (
        f"<b>📺 {html(episode.movie.title)} — {episode.label}</b>\n\n"
        f"Nomi: {html(episode.title or '—')}\n"
        f"Tomoshalar: {episode.views}\n"
        f"Fayllar: {' · '.join(files)}"
    )


async def _start_add_episode(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext, movie_id: int
) -> None:
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None or not movie.is_series:
        await callback.answer("Serial topilmadi.", show_alert=True)
        return
    await state.clear()
    await state.set_state(AddEpisode.season)
    await state.update_data(
        movie_id=movie.id,
        season=1,
        episode_number=1,
        title=None,
        q480=None,
        q720=None,
        q1080=None,
    )
    default_season = max(movie.seasons) if movie.seasons else 1
    await state.update_data(default_season=default_season)
    await callback.answer()
    await _prompt(
        callback,
        f"<b>➕ Serialga qism qo‘shish: {html(movie.title)}</b>\n\n"
        f"Fasl raqamini yuboring (standart: {default_season}).\n"
        "Qism raqami avtomatik belgilanadi.",
    )


@router.callback_query(F.data.startswith("adm:epadd:"))
async def add_episode_entry(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext
) -> None:
    try:
        movie_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Serial noto‘g‘ri.", show_alert=True)
        return
    await _start_add_episode(callback, session, state, movie_id)


@router.message(AddEpisode.season, F.text)
async def add_episode_season(
    message: Message, session: AsyncSession, state: FSMContext
) -> None:
    data = await state.get_data()
    raw = (message.text or "").strip()
    if _skip(raw):
        season = int(data.get("default_season") or 1)
    else:
        try:
            season = int(raw)
            if not 1 <= season <= 100:
                raise ValueError
        except ValueError:
            await message.answer("1 dan 100 gacha fasl raqamini yuboring yoki /skip buyrug‘ini kiriting.")
            return
    number = await episodes_q.max_number(session, int(data["movie_id"]), season) + 1
    await state.update_data(season=season, episode_number=number)
    await state.set_state(AddEpisode.title)
    await message.answer(
        f"<b>Qism nomi</b>\n\nAvtomatik raqam: <b>S{season:02d}E{number:02d}</b>\n"
        "Qism nomini yuboring yoki /skip buyrug‘ini kiriting.",
        reply_markup=_cancel_markup(),
    )


@router.message(AddEpisode.title, F.text)
async def add_episode_title(message: Message, state: FSMContext) -> None:
    title = None if _skip(message.text) else (message.text or "").strip()[:255]
    await state.update_data(title=title)
    await state.set_state(AddEpisode.q480)
    await message.answer("<b>480p fayl</b>\n\nVideo yoki hujjat yuboring yoxud /skip buyrug‘ini kiriting.")


@router.message(AddEpisode.q480)
async def add_episode_q480(message: Message, state: FSMContext) -> None:
    await _episode_quality_step(message, state, "q480", "480p", AddEpisode.q720, "720p")


@router.message(AddEpisode.q720)
async def add_episode_q720(message: Message, state: FSMContext) -> None:
    await _episode_quality_step(message, state, "q720", "720p", AddEpisode.q1080, "1080p")


@router.message(AddEpisode.q1080)
async def add_episode_q1080(message: Message, state: FSMContext) -> None:
    ok = await _episode_quality_step(
        message, state, "q1080", "1080p", None, None
    )
    if not ok:
        return
    data = await state.get_data()
    if not any(data.get(key) for key in ("q480", "q720", "q1080")):
        await state.set_state(AddEpisode.q480)
        await message.answer(
            "⚠️ Kamida bitta sifatdagi video kerak. 480p faylni yuboring."
        )
        return
    await state.set_state(AddEpisode.confirm)
    files = ", ".join(
        label
        for key, label in (("q480", "480p"), ("q720", "720p"), ("q1080", "1080p"))
        if data.get(key)
    )
    await message.answer(
        "<b>✅ Qismni tasdiqlash</b>\n\n"
        f"Fasl {data['season']} · Qism {data['episode_number']}\n"
        f"Nomi: {html(data.get('title') or '—')}\n"
        f"Fayllar: {files}",
        reply_markup=episode_add_confirm_keyboard(int(data["movie_id"])),
    )


async def _episode_quality_step(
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


@router.callback_query(StateFilter(AddEpisode.confirm), F.data == "adm:ep_save")
async def save_episode(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    user: User,
    is_owner: bool = False,
) -> None:
    data = await state.get_data()
    movie_id = int(data["movie_id"])
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await callback.answer("Serial topilmadi.", show_alert=True)
        return

    season = int(data["season"])
    number = int(data["episode_number"])
    latest = await episodes_q.max_number(session, movie_id, season)
    if number <= latest:
        number = latest + 1

    await episodes_q.create(
        session,
        movie_id=movie_id,
        season=season,
        episode_number=number,
        title=data.get("title"),
        file_480=data.get("q480"),
        file_720=data.get("q720"),
        file_1080=data.get("q1080"),
    )
    await state.clear()
    await callback.answer(f"✅ S{season:02d}E{number:02d} saqlandi.")
    await send_admin_movie(
        callback.bot, session, movie_id, user.id, is_owner=is_owner
    )


@router.callback_query(F.data.startswith("adm:eps:"))
async def episode_list(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    try:
        movie_id = int(callback.data.split(":")[2])
        page = int(callback.data.split(":")[3]) if len(callback.data.split(":")) > 3 else 0
    except (ValueError, IndexError):
        await callback.answer("Qismlar ro‘yxati noto‘g‘ri.", show_alert=True)
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None:
        await callback.answer("Serial topilmadi.", show_alert=True)
        return
    episodes = await episodes_q.list_for_movie(session, movie_id)
    safe_page, pages = page_info(page, PER_PAGE, len(episodes))
    start = safe_page * PER_PAGE
    visible = episodes[start : start + PER_PAGE]

    if not episodes:
        await callback.answer("Hali qismlar yo‘q.", show_alert=True)
        return
    rows: list[list[InlineKeyboardButton]] = []
    for episode in visible:
        qualities = "/".join(episode.available_qualities) or "fayllar yo‘q"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{episode.label} · {qualities}"[:60],
                    callback_data=f"adm:ep:{episode.id}",
                )
            ]
        )
    nav = []
    if safe_page > 0:
        nav.append(
            InlineKeyboardButton(
                text="⬅️ Oldingi", callback_data=f"adm:eps:{movie_id}:{safe_page - 1}"
            )
        )
    nav.append(InlineKeyboardButton(text=f"{safe_page + 1}/{pages}", callback_data="noop"))
    if safe_page + 1 < pages:
        nav.append(
            InlineKeyboardButton(
                text="Keyingi ➡️", callback_data=f"adm:eps:{movie_id}:{safe_page + 1}"
            )
        )
    rows.append(nav)
    rows.append(
        [
            InlineKeyboardButton(
                text="➕ Qism qo‘shish", callback_data=f"adm:epadd:{movie_id}"
            ),
            InlineKeyboardButton(text="🎬 Kino", callback_data=f"adm:movie:{movie_id}"),
        ]
    )
    await callback.answer()
    await safe_edit_text(
        callback,
        f"<b>🎞 {html(movie.title)} — qismlar</b>\n"
        f"<i>{len(episodes)} ta · sahifa {safe_page + 1}/{pages}</i>",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.callback_query(F.data.startswith("adm:ep:"))
async def episode_detail(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        episode_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Qism noto‘g‘ri.", show_alert=True)
        return
    episode = await episodes_q.get(session, episode_id)
    if episode is None:
        await callback.answer("Qism topilmadi.", show_alert=True)
        return
    await callback.answer()
    await safe_edit_text(
        callback,
        await _episode_text(episode),
        episode_admin_keyboard(episode, episode.movie_id),
    )


@router.callback_query(F.data.startswith("adm:eptitle:"))
async def edit_episode_title_entry(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext
) -> None:
    try:
        episode_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Qism noto‘g‘ri.", show_alert=True)
        return
    episode = await episodes_q.get(session, episode_id)
    if episode is None:
        await callback.answer("Qism topilmadi.", show_alert=True)
        return
    await state.set_state(EditEpisode.title)
    await state.update_data(episode_id=episode.id)
    await callback.answer()
    await _prompt(callback, "<b>✏️ Qism nomi</b>\n\nYangi nomni yuboring yoki tozalash uchun /skip buyrug‘ini kiriting.")


@router.message(EditEpisode.title, F.text)
async def edit_episode_title(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    user: User,
    is_owner: bool = False,
) -> None:
    data = await state.get_data()
    episode = await episodes_q.get(session, int(data["episode_id"]))
    if episode is None:
        await state.clear()
        await message.answer("Qism topilmadi.")
        return
    episode.title = None if _skip(message.text) else (message.text or "").strip()[:255]
    await session.flush()
    await state.clear()
    await send_admin_movie(
        message.bot, session, episode.movie_id, user.id, is_owner=is_owner
    )


@router.callback_query(F.data.startswith("adm:epq:"))
async def replace_quality_entry(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext
) -> None:
    try:
        _, _, raw_id, raw_quality = callback.data.split(":")
        episode_id = int(raw_id)
        quality = quality_from_key(raw_quality)
    except (ValueError, IndexError):
        await callback.answer("Video sifati noto‘g‘ri.", show_alert=True)
        return
    if quality is None:
        await callback.answer("Video sifati noto‘g‘ri.", show_alert=True)
        return
    episode = await episodes_q.get(session, episode_id)
    if episode is None:
        await callback.answer("Qism topilmadi.", show_alert=True)
        return
    await state.set_state(EditEpisode.replace_quality)
    await state.update_data(episode_id=episode.id, quality=quality)
    await callback.answer()
    await _prompt(
        callback,
        f"<b>🔄 Almashtirish: {quality}</b>\n\nVideo yoki hujjat yuboring yoxud shu sifatni o‘chirish uchun /skip buyrug‘ini kiriting.",
    )


@router.message(EditEpisode.replace_quality)
async def replace_quality_save(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    user: User,
    is_owner: bool = False,
) -> None:
    data = await state.get_data()
    episode = await episodes_q.get(session, int(data["episode_id"]))
    quality = data.get("quality")
    if episode is None or quality not in {"480p", "720p", "1080p"}:
        await state.clear()
        await message.answer("Qism topilmadi.")
        return
    field = "file_" + quality_key(quality)
    if message.text and _skip(message.text):
        setattr(episode, field, None)
    elif message.video or message.document:
        try:
            cached = await cache_media(message.bot, message)
        except MediaStorageError as error:
            await message.answer(f"⚠️ {error}")
            return
        setattr(episode, field, cached.file_id)
    else:
        await message.answer("Video yoki hujjat yuboring yoxud /skip buyrug‘ini kiriting.")
        return

    await session.flush()
    await state.clear()
    await send_admin_movie(
        message.bot, session, episode.movie_id, user.id, is_owner=is_owner
    )


@router.callback_query(F.data.startswith("adm:epdel:"))
async def delete_episode_confirm(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    try:
        episode_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Qism noto‘g‘ri.", show_alert=True)
        return
    episode = await episodes_q.get(session, episode_id)
    if episode is None:
        await callback.answer("Qism topilmadi.", show_alert=True)
        return
    await callback.answer()
    await safe_edit_text(
        callback,
        f"<b>🗑 O‘chirish {episode.label}?</b>",
        episode_delete_keyboard(episode, episode.movie_id),
    )


@router.callback_query(F.data.startswith("adm:epdelok:"))
async def delete_episode(
    callback: CallbackQuery, session: AsyncSession
) -> None:
    try:
        episode_id = int(callback.data.split(":")[2])
    except (ValueError, IndexError):
        await callback.answer("Qism noto‘g‘ri.", show_alert=True)
        return
    episode = await episodes_q.get(session, episode_id)
    if episode is None:
        await callback.answer("Allaqachon o‘chirilgan.", show_alert=True)
        return
    movie_id = episode.movie_id
    await episodes_q.delete(session, episode)
    await callback.answer("Qism o‘chirildi.")
    await callback.bot.send_message(callback.from_user.id, "✅ Qism o‘chirildi.")
    from bot.handlers.admin.common import send_admin_movie as resend

    await resend(callback.bot, session, movie_id, callback.from_user.id)


@router.message(Command("addepisode"))
async def add_episode_from_reply(
    message: Message,
    command: CommandObject,
    session: AsyncSession,
    user: User,
) -> None:
    """Videoga javoban /addepisode <kod> [fasl] [480|720|1080] yuboring."""
    if not message.reply_to_message:
        await message.answer(
            "Video yoki hujjatga javoban quyidagini yuboring:\n"
            "<code>/addepisode &lt;movie_code&gt; [season] [480|720|1080]</code>"
        )
        return
    args = (command.args or "").split()
    if not args:
        await message.answer("Foydalanish: /addepisode &lt;movie_code&gt; [season] [quality]")
        return
    try:
        movie_id = int(args[0])
    except ValueError:
        await message.answer("Kino kodi raqamlardan iborat bo‘lishi kerak.")
        return
    movie = await movies_q.get_detail(session, movie_id)
    if movie is None or not movie.is_series:
        await message.answer("Bu kod serialga tegishli emas.")
        return

    season = await episodes_q.last_season(session, movie_id)
    if len(args) >= 2:
        try:
            season = int(args[1])
        except ValueError:
            await message.answer("Fasl raqam bilan ko‘rsatilishi kerak.")
            return
    quality = "1080p"
    if len(args) >= 3:
        parsed = quality_from_key(args[2].replace("p", ""))
        if parsed is None:
            await message.answer("Sifat 480, 720 yoki 1080 bo‘lishi kerak.")
            return
        quality = parsed

    source = message.reply_to_message
    if not (source.video or source.document):
        await message.answer("Rasm yoki matnga emas, video yoki hujjatga javob bering.")
        return
    try:
        cached = await cache_media(message.bot, source)
    except MediaStorageError as error:
        await message.answer(f"⚠️ {error}")
        return

    number = await episodes_q.max_number(session, movie_id, season) + 1
    episode = await episodes_q.create(
        session,
        movie_id=movie_id,
        season=season,
        episode_number=number,
        title=None,
        **{"file_" + quality_key(quality): cached.file_id},
    )
    await message.answer(
        f"✅ Qo‘shildi: <b>{episode.label}</b> to {html(movie.title)} · {quality}."
    )
