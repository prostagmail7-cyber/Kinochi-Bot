"""Movie cards, quality selectors, series and pagination keyboards."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.database.models import Episode, Movie
from bot.utils.formatting import movie_button_text, quality_key


def movie_detail_keyboard(
    movie: Movie,
    *,
    is_saved: bool,
    is_admin: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if movie.is_series:
        rows.append(
            [
                InlineKeyboardButton(
                    text="📺 Fasllar va qismlar", callback_data=f"series:{movie.id}"
                )
            ]
        )
    else:
        rows.append(
            [InlineKeyboardButton(text="▶️ Tomosha qilish", callback_data=f"quality:m:{movie.id}")]
        )

    save_label = "💾 Sevimlilardan o‘chirish" if is_saved else "💾 Sevimlilarga saqlash"
    save_action = "unsave" if is_saved else "save"
    rows.append(
        [
            InlineKeyboardButton(text=save_label, callback_data=f"{save_action}:{movie.id}"),
            InlineKeyboardButton(
                text="🔗 Ulashish",
                switch_inline_query_current_chat=str(movie.id),
            ),
        ]
    )
    if is_admin:
        rows.append(
            [InlineKeyboardButton(text="🛠 Kinoni boshqarish", callback_data=f"adm:movie:{movie.id}")]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def quality_keyboard(movie: Movie, *, episode: Episode | None = None) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    source = episode or movie
    for quality in source.available_qualities:
        key = quality_key(quality)
        if episode is None:
            callback = f"play:m:{movie.id}:{key}"
        else:
            callback = f"play:e:{episode.id}:{key}"
        rows.append([InlineKeyboardButton(text=f"▶️ {quality}", callback_data=callback)])
    if episode is None:
        rows.append(
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data=f"movie:{movie.id}")]
        )
    else:
        rows.append(
            [
                InlineKeyboardButton(
                    text="⬅️ Qismlarga qaytish",
                    callback_data=f"eps:{movie.id}:{episode.season}:0",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def seasons_keyboard(movie: Movie) -> InlineKeyboardMarkup:
    seasons = movie.seasons
    rows: list[list[InlineKeyboardButton]] = []
    if len(seasons) == 1:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"▶️ Fasl {seasons[0]}",
                    callback_data=f"eps:{movie.id}:{seasons[0]}:0",
                )
            ]
        )
    else:
        pair: list[InlineKeyboardButton] = []
        for season in seasons:
            pair.append(
                InlineKeyboardButton(
                    text=f"Fasl {season}", callback_data=f"eps:{movie.id}:{season}:0"
                )
            )
            if len(pair) == 2:
                rows.append(pair)
                pair = []
        if pair:
            rows.append(pair)
    rows.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data=f"movie:{movie.id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def episode_list_keyboard(
    movie: Movie,
    season: int,
    episodes: list[Episode],
    page: int,
    pages: int,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for episode in episodes:
        pair.append(
            InlineKeyboardButton(
                text=episode.label, callback_data=f"quality:e:{episode.id}"
            )
        )
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(
            InlineKeyboardButton(
                text="⬅️ Oldingi", callback_data=f"eps:{movie.id}:{season}:{page - 1}"
            )
        )
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{pages}", callback_data="noop"))
    if page + 1 < pages:
        nav.append(
            InlineKeyboardButton(
                text="Keyingi ➡️", callback_data=f"eps:{movie.id}:{season}:{page + 1}"
            )
        )
    rows.append(nav)
    rows.append(
        [
            InlineKeyboardButton(text="⬅️ Fasllar", callback_data=f"series:{movie.id}"),
            InlineKeyboardButton(text="🎬 Kino", callback_data=f"movie:{movie.id}"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def player_keyboard(movie: Movie, episode: Episode | None, next_episode: Episode | None, quality: str) -> InlineKeyboardMarkup:
    key = quality_key(quality)
    rows: list[list[InlineKeyboardButton]] = []
    if episode is not None and next_episode is not None:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"⏭ Keyingi qism · {next_episode.label}",
                    callback_data=f"next:{episode.id}:{key}",
                )
            ]
        )
    if movie.is_series and episode is not None:
        rows.append(
            [
                InlineKeyboardButton(
                    text="📺 Barcha qismlar",
                    callback_data=f"eps:{movie.id}:{episode.season}:0",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="🎬 Kino ma’lumoti", callback_data=f"movie:{movie.id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def movie_list_keyboard(
    movies: list[Movie],
    *,
    page: int,
    pages: int,
    prefix: str,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for movie in movies:
        rows.append(
            [
                InlineKeyboardButton(
                    text=movie_button_text(movie), callback_data=f"movie:{movie.id}"
                )
            ]
        )
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(
            InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"{prefix}:{page - 1}")
        )
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{pages}", callback_data="noop"))
    if page + 1 < pages:
        nav.append(
            InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"{prefix}:{page + 1}")
        )
    rows.append(nav)
    rows.append([InlineKeyboardButton(text="🏠 Bosh menyu", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
