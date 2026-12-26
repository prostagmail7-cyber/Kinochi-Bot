"""Inline klaviaturalar (foydalanuvchi qismi)."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.database.models import Channel, Episode, Genre, Movie, User
from bot.i18n import t, normalize_lang
from bot.keyboards.callbacks import (
    EpisodeCB,
    GenreCB,
    LangCB,
    MenuCB,
    MovieCB,
    NoopCB,
    PageCB,
    PayCB,
    PremiumCB,
    SubCheckCB,
)


# ------------------------------------------------------------------
#  Yordamchilar
# ------------------------------------------------------------------
def _nav_row(section: str, page: int, total_pages: int, lang, extra: str = "") -> list[InlineKeyboardButton] | None:
    if total_pages <= 1:
        return None
    lng = normalize_lang(lang)
    row: list[InlineKeyboardButton] = []
    if page > 1:
        row.append(
            InlineKeyboardButton(
                text=t(lng, "common.prev"),
                callback_data=PageCB(section=section, page=page - 1, extra=extra).pack(),
            )
        )
    row.append(
        InlineKeyboardButton(
            text=t(lng, "common.page", current=page, total=total_pages),
            callback_data=NoopCB().pack(),
        )
    )
    if page < total_pages:
        row.append(
            InlineKeyboardButton(
                text=t(lng, "common.next"),
                callback_data=PageCB(section=section, page=page + 1, extra=extra).pack(),
            )
        )
    return row


# ------------------------------------------------------------------
#  Til tanlash
# ------------------------------------------------------------------
def language_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("uz", "lang.uz"),
                    callback_data=LangCB(code="uz").pack(),
                ),
                InlineKeyboardButton(
                    text=t("ru", "lang.ru"),
                    callback_data=LangCB(code="ru").pack(),
                ),
            ]
        ]
    )


# ------------------------------------------------------------------
#  Kinolar ro'yxati
# ------------------------------------------------------------------
def movies_list_kb(
    items: list[Movie],
    lang,
    *,
    section: str = "movies",
    page: int = 1,
    total_pages: int = 1,
    extra: str = "",
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for movie in items:
        year = f" ({movie.year})" if movie.year else ""
        badge = "💎 " if movie.is_premium else ""
        builder.button(
            text=f"{badge}🎬 {movie.title}{year}",
            callback_data=MovieCB(
                action="view",
                movie_id=movie.id,
                page=page,
                src=section,
                extra=extra if section == "genre" else "",
            ).pack(),
        )
    builder.adjust(1)

    nav = _nav_row(section, page, total_pages, lng, extra)
    if nav:
        builder.row(*nav)
    return builder.as_markup()


# ------------------------------------------------------------------
#  Kino kartochkasi
# ------------------------------------------------------------------
def movie_card_kb(
    movie: Movie,
    lang,
    *,
    is_saved: bool = False,
    is_serial: bool = False,
    back_section: str = "movies",
    back_page: int = 1,
    extra: str = "",
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()

    def _movie_cb(action: str, page: int = back_page) -> str:
        return MovieCB(
            action=action,
            movie_id=movie.id,
            page=page,
            src=back_section,
            extra=extra,
        ).pack()

    watch_action = "episodes" if is_serial else "watch"
    builder.button(
        text=t(lng, "movie.open"),
        callback_data=_movie_cb(watch_action),
    )
    if is_saved:
        builder.button(
            text=t(lng, "movie.unsave"),
            callback_data=_movie_cb("unsave"),
        )
    else:
        builder.button(
            text=t(lng, "movie.save"),
            callback_data=_movie_cb("save"),
        )
    builder.button(
        text=t(lng, "movie.similar"),
        callback_data=_movie_cb("similar", 1),
    )
    builder.button(
        text=t(lng, "movie.share"),
        callback_data=_movie_cb("share"),
    )
    builder.button(
        text=t(lng, "favorites.watch_later"),
        callback_data=_movie_cb("later"),
    )
    builder.adjust(2, 2, 1)
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "common.back"),
            callback_data=PageCB(
                section=back_section, page=back_page, extra=extra
            ).pack(),
        )
    )
    return builder.as_markup()


# ------------------------------------------------------------------
#  Serial qismlari
# ------------------------------------------------------------------
def episodes_kb(
    movie: Movie,
    episodes: list[Episode],
    lang,
    *,
    per_row: int = 5,
    src: str = "movies",
    extra: str = "",
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for ep in episodes:
        label = ep.label
        if ep.is_premium:
            label = f"💎 {label}"
        builder.button(
            text=label,
            callback_data=EpisodeCB(movie_id=movie.id, episode_id=ep.id).pack(),
        )
    builder.adjust(per_row)
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "common.back"),
            callback_data=MovieCB(
                action="view",
                movie_id=movie.id,
                page=1,
                src=src,
                extra=extra,
            ).pack(),
        )
    )
    return builder.as_markup()


# ------------------------------------------------------------------
#  Janrlar
# ------------------------------------------------------------------
def genres_kb(genres: list[Genre], lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for genre in genres:
        builder.button(
            text=genre.display_name(lng),
            callback_data=GenreCB(genre_id=genre.id, page=1).pack(),
        )
    builder.adjust(2)
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "common.main_menu"),
            callback_data=MenuCB(action="main").pack(),
        )
    )
    return builder.as_markup()


# ------------------------------------------------------------------
#  Majburiy obuna
# ------------------------------------------------------------------
def subscription_kb(channels: list[Channel], lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for channel in channels:
        title = channel.title or str(channel.chat_id)
        builder.row(
            InlineKeyboardButton(
                text=t(lng, "subscription.channel_button", title=title),
                url=channel.url,
            )
        )
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "subscription.check"),
            callback_data=SubCheckCB().pack(),
        )
    )
    return builder.as_markup()


# ------------------------------------------------------------------
#  Premium va to'lov
# ------------------------------------------------------------------
def premium_kb(
    lang,
    *,
    price_1m: str,
    price_3m: str,
    movie: Movie | None = None,
    movie_price: str = "",
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    builder.button(
        text=t(lng, "premium.subscription_1m", price=price_1m),
        callback_data=PremiumCB(action="sub1m", movie_id=movie.id if movie else 0).pack(),
    )
    builder.button(
        text=t(lng, "premium.subscription_3m", price=price_3m),
        callback_data=PremiumCB(action="sub3m", movie_id=movie.id if movie else 0).pack(),
    )
    if movie is not None:
        builder.button(
            text=t(lng, "premium.single_movie", price=movie_price),
            callback_data=PremiumCB(action="movie", movie_id=movie.id).pack(),
        )
    builder.button(
        text=t(lng, "premium.promo_button"),
        callback_data=PremiumCB(action="promo", movie_id=movie.id if movie else 0).pack(),
    )
    builder.button(
        text=t(lng, "payment.my_button"),
        callback_data=PremiumCB(action="my").pack(),
    )
    builder.adjust(1)
    return builder.as_markup()


def payment_methods_kb(
    lang,
    *,
    kind: str,
    movie_id: int = 0,
    available: dict[str, bool] | None = None,
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    available = available or {"stars": True, "click": False, "payme": False}
    builder = InlineKeyboardBuilder()
    labels = {
        "stars": t(lng, "payment.stars"),
        "click": t(lng, "payment.click"),
        "payme": t(lng, "payment.payme"),
    }
    for provider in ("stars", "click", "payme"):
        if available.get(provider):
            builder.button(
                text=labels[provider],
                callback_data=PayCB(
                    provider=provider, kind=kind, movie_id=movie_id
                ).pack(),
            )
    builder.adjust(1)
    return builder.as_markup()


def promo_prompt_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.cancel"),
                    callback_data=MenuCB(action="main").pack(),
                )
            ]
        ]
    )


# ------------------------------------------------------------------
#  Tasdiqlash
# ------------------------------------------------------------------
def confirm_kb(
    lang, *, action: str, item_id: int = 0, yes_text: str | None = None
) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    from bot.keyboards.callbacks import ConfirmCB

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=yes_text or t(lng, "common.yes"),
                    callback_data=ConfirmCB(action=action, item_id=item_id).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lng, "common.no"),
                    callback_data=MenuCB(action="main").pack(),
                ),
            ]
        ]
    )


def back_to_menu_kb(lang) -> InlineKeyboardMarkup:
    lng = normalize_lang(lang)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lng, "common.main_menu"),
                    callback_data=MenuCB(action="main").pack(),
                )
            ]
        ]
    )


def history_kb(items, lang) -> InlineKeyboardMarkup:
    """items: list[(id, query)]."""
    from bot.keyboards.callbacks import HistoryCB

    lng = normalize_lang(lang)
    builder = InlineKeyboardBuilder()
    for item_id, query in items:
        label = query if len(query) <= 40 else query[:39] + "…"
        builder.button(
            text=f"🔍 {label}",
            callback_data=HistoryCB(action="pick", value=str(item_id)).pack(),
        )
    builder.adjust(1)
    if items:
        builder.row(
            InlineKeyboardButton(
                text=t(lng, "search.clear_history"),
                callback_data=HistoryCB(action="clear").pack(),
            )
        )
    builder.row(
        InlineKeyboardButton(
            text=t(lng, "common.main_menu"),
            callback_data=MenuCB(action="main").pack(),
        )
    )
    return builder.as_markup()
