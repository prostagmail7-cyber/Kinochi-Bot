"""Admin panel inline klaviaturalari."""

from __future__ import annotations

import math

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.database.models import Episode, Genre, Movie, MovieType
from bot.i18n import normalize_lang, t
from bot.keyboards.callbacks import AdminCB, AdminGenreCB, ConfirmCB

QUALITIES = ["480p", "720p", "1080p", "4K"]

_TYPE_KEYS = {
    MovieType.MOVIE: "admin.type_movie",
    MovieType.SERIAL: "admin.type_serial",
    MovieType.ANIME: "admin.type_anime",
    MovieType.CARTOON: "admin.type_cartoon",
}

FIELD_KEYS = [
    ("title", "admin.field_title"),
    ("year", "admin.field_year"),
    ("genres", "admin.field_genres"),
    ("country", "admin.field_country"),
    ("language", "admin.field_language"),
    ("quality", "admin.field_quality"),
    ("rating", "admin.field_rating"),
    ("duration", "admin.field_duration"),
    ("actors", "admin.field_actors"),
    ("director", "admin.field_director"),
    ("description_uz", "admin.field_description_uz"),
    ("description_ru", "admin.field_description_ru"),
    ("poster", "admin.field_poster"),
    ("video", "admin.field_video"),
    ("trailer", "admin.field_trailer"),
    ("is_premium", "admin.field_premium"),
    ("price", "admin.field_price"),
]


def movie_type_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for mtype, key in _TYPE_KEYS.items():
        builder.button(
            text=t(lng, key),
            callback_data=AdminCB(action=f"type_{mtype.value}").pack(),
        )
    builder.adjust(2)
    return builder.as_markup()


def premium_choice_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"💎 {t(lng, 'common.yes')}",
                    callback_data=AdminCB(action="premium_yes").pack(),
                ),
                InlineKeyboardButton(
                    text=f"🆓 {t(lng, 'common.no')}",
                    callback_data=AdminCB(action="premium_no").pack(),
                ),
            ]
        ]
    )


def quality_kb(lang) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for quality in QUALITIES:
        builder.button(
            text=quality,
            callback_data=AdminCB(action=f"quality_{quality}").pack(),
        )
    builder.adjust(4)
    return builder.as_markup()


def genre_select_kb(
    genres: list[Genre], selected_ids: set[int], lang
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for genre in genres:
        mark = "✅ " if genre.id in selected_ids else ""
        builder.button(
            text=f"{mark}{genre.display_name(lng)}",
            callback_data=AdminGenreCB(genre_id=genre.id).pack(),
        )
    builder.adjust(2)
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "common.done"),
            callback_data=AdminCB(action="genres_done").pack(),
        )
    )
    return builder.as_markup()


def admin_list_kb(
    items: list[Movie], lang, page: int, total_pages: int
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for movie in items:
        year = f" ({movie.year})" if movie.year else ""
        badge = "💎 " if movie.is_premium else ""
        builder.button(
            text=f"{badge}🎬 {movie.title}{year}",
            callback_data=AdminCB(action="item", item_id=movie.id).pack(),
        )
    builder.adjust(1)

    nav: list[InlineKeyboardButton] = []
    if page > 1:
        nav.append(
            InlineKeyboardButton(
                text=t(lng, "common.prev"),
                callback_data=AdminCB(action="list", item_id=page - 1).pack(),
            )
        )
    nav.append(
        InlineKeyboardButton(
            text=t(lng, "common.page", current=page, total=total_pages),
            callback_data=AdminCB(action="noop").pack(),
        )
    )
    if page < total_pages:
        nav.append(
            InlineKeyboardButton(
                text=t(lng, "common.next"),
                callback_data=AdminCB(action="list", item_id=page + 1).pack(),
            )
        )
    builder.row(*nav)
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "menu.admin"),
            callback_data=AdminCB(action="panel").pack(),
        )
    )
    return builder.as_markup()


def admin_item_kb(
    movie: Movie, lang, *, has_episodes: bool = False
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    builder.button(
        text=t(lng, "admin.edit_movie"),
        callback_data=AdminCB(action="edit", item_id=movie.id).pack(),
    )
    builder.button(
        text=t(lng, "admin.delete_movie"),
        callback_data=AdminCB(action="delete", item_id=movie.id).pack(),
    )
    builder.adjust(2)
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "movie.open"),
            callback_data=AdminCB(action="preview", item_id=movie.id).pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "admin.post"),
            callback_data=AdminCB(action="post", item_id=movie.id).pack(),
        )
    )
    if movie.is_serial:
        builder.row(
            InlineKeyboardButton(
                text=t(lng, "admin.episodes_button"),
                callback_data=AdminCB(action="episodes", item_id=movie.id).pack(),
            )
        )
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "menu.movies_list"),
            callback_data=AdminCB(action="list", item_id=1).pack(),
        )
    )
    return builder.as_markup()


def delete_confirm_kb(movie: Movie, lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.yes"),
                    callback_data=ConfirmCB(action="delete_movie", item_id=movie.id).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "common.no"),
                    callback_data=AdminCB(action="item", item_id=movie.id).pack(),
                ),
            ]
        ]
    )


def save_confirm_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.yes"),
                    callback_data=ConfirmCB(action="save_movie").pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "common.cancel"),
                    callback_data=ConfirmCB(action="cancel_save").pack(),
                ),
            ]
        ]
    )


def more_episodes_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.yes"),
                    callback_data=AdminCB(action="more_yes").pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "common.no"),
                    callback_data=AdminCB(action="more_no").pack(),
                ),
            ]
        ]
    )


def episodes_admin_kb(
    movie: Movie, episodes: list[Episode], lang
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for ep in episodes:
        label = f"{ep.season}x{ep.episode_num}"
        if ep.title:
            label += f" · {ep.title}"
        builder.button(
            text=label[:60],
            callback_data=AdminCB(action="episode_view", item_id=ep.id).pack(),
        )
    builder.adjust(3)
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "admin.add_episode"),
            callback_data=AdminCB(action="add_episode", item_id=movie.id).pack(),
        )
    )
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "common.back"),
            callback_data=AdminCB(action="item", item_id=movie.id).pack(),
        )
    )
    return builder.as_markup()


def episode_view_kb(
    movie: Movie, episode: Episode, lang
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.yes"),
                    callback_data=ConfirmCB(
                        action="delete_episode", item_id=episode.id
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "common.no"),
                    callback_data=AdminCB(
                        action="episodes", item_id=movie.id
                    ).pack(),
                ),
            ]
        ]
    )


def edit_fields_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for key, text_key in FIELD_KEYS:
        builder.button(
            text=t(lng, text_key),
            callback_data=AdminCB(action=f"editfield_{key}").pack(),
        )
    builder.adjust(2)
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "menu.admin"),
            callback_data=AdminCB(action="panel").pack(),
        )
    )
    return builder.as_markup()


def back_to_admin_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "menu.admin"),
                    callback_data=AdminCB(action="panel").pack(),
                )
            ]
        ]
    )


def page_count(total: int, per_page: int) -> int:
    return max(1, math.ceil(total / per_page))


def broadcast_confirm_kb(count: int, lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.yes"),
                    callback_data=ConfirmCB(action="broadcast_send").pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "common.no"),
                    callback_data=ConfirmCB(action="broadcast_cancel").pack(),
                ),
            ]
        ]
    )


def stats_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "admin.stats_refresh"),
                    callback_data=AdminCB(action="stats").pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=t(lng, "menu.admin"),
                    callback_data=AdminCB(action="panel").pack(),
                )
            ],
        ]
    )


def post_result_kb(movie: Movie, lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "admin.post"),
                    callback_data=AdminCB(action="post", item_id=movie.id).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "menu.admin"),
                    callback_data=AdminCB(action="panel").pack(),
                ),
            ]
        ]
    )
