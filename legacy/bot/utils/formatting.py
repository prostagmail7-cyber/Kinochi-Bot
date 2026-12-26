"""Matn formatlash yordamchilari (HTML xavfsiz)."""

from __future__ import annotations

from datetime import datetime
from html import escape

from bot.database.models import Movie, User
from bot.database.queries.users import is_premium_active
from bot.i18n import normalize_lang, t


def fmt_number(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def fmt_price(amount: int, currency: str = "so'm") -> str:
    return f"{fmt_number(amount)} {currency}"


def fmt_duration(minutes: int | None, lang) -> str:
    if not minutes:
        return ""
    lng = normalize_lang(lang)
    hours, mins = divmod(int(minutes), 60)
    h_unit = "soat" if lng.value == "uz" else "ч"
    m_unit = "daq" if lng.value == "uz" else "мин"
    parts: list[str] = []
    if hours:
        parts.append(f"{hours} {h_unit}")
    if mins:
        parts.append(f"{mins} {m_unit}")
    return " ".join(parts)


def fmt_date(value: datetime | None) -> str:
    if value is None:
        return "—"
    return value.strftime("%d.%m.%Y")


def movie_card_text(movie: Movie, lang) -> str:
    """Kino kartochkasi matni."""
    lng = normalize_lang(lang)
    lines: list[str] = []

    if movie.is_premium:
        lines.append(t(lng, "movie.premium_badge"))

    year = f" ({movie.year})" if movie.year else ""
    lines.append(f"🎬 <b>{escape(movie.title)}</b>{year}")
    lines.append("━━━━━━━━━━━━━━")

    genres_list = movie.__dict__.get("genres") or []
    if genres_list:
        genres = ", ".join(g.display_name(lng) for g in genres_list)
        lines.append(t(lng, "movie.genre", genres=escape(genres)))
    if movie.country:
        lines.append(t(lng, "movie.country", country=escape(movie.country)))
    if movie.language:
        lines.append(t(lng, "movie.language", language=escape(movie.language)))
    if movie.duration:
        lines.append(t(lng, "movie.duration", duration=fmt_duration(movie.duration, lng)))
    if movie.rating:
        lines.append(t(lng, "movie.rating", rating=movie.rating))
    if movie.quality:
        lines.append(t(lng, "movie.quality", quality=escape(movie.quality)))
    lines.append(t(lng, "movie.code", code=escape(movie.code)))
    lines.append(t(lng, "movie.views", count=fmt_number(movie.views)))

    description = movie.description_for(lng)
    if description:
        lines.append("")
        lines.append(f"📝 {escape(description)}")

    return "\n".join(lines)


def video_caption(movie: Movie, lang) -> str:
    """Video ostidagi qisqa izoh (caption limitiga mos)."""
    lng = normalize_lang(lang)
    year = f" ({movie.year})" if movie.year else ""
    lines = [f"🎬 <b>{escape(movie.title)}</b>{year}"]
    if movie.quality:
        lines.append(t(lng, "movie.quality", quality=escape(movie.quality)))
    lines.append(t(lng, "movie.code", code=escape(movie.code)))
    return "\n".join(lines)


def post_caption(
    movie: Movie, lang, bot_username: str = "", episodes_count: int = 0
) -> str:
    """Post kanalga joylash uchun izoh (caption)."""
    lng = normalize_lang(lang)
    header_key = "post.header_serial" if movie.is_serial else "post.header_movie"
    lines: list[str] = [t(lng, header_key)]

    year = f" ({movie.year})" if movie.year else ""
    lines.append(f"🎬 <b>{escape(movie.title)}</b>{year}")
    lines.append("━━━━━━━━━━━━━━")

    if movie.is_premium:
        lines.append(t(lng, "movie.premium_badge"))
    genres_list = movie.__dict__.get("genres") or []
    if genres_list:
        genres = ", ".join(g.display_name(lng) for g in genres_list)
        lines.append(t(lng, "movie.genre", genres=escape(genres[:200])))
    if movie.country:
        lines.append(t(lng, "movie.country", country=escape(movie.country)))
    if movie.language:
        lines.append(t(lng, "movie.language", language=escape(movie.language)))
    if movie.duration:
        lines.append(t(lng, "movie.duration", duration=fmt_duration(movie.duration, lng)))
    if movie.rating:
        lines.append(t(lng, "movie.rating", rating=movie.rating))
    if movie.quality:
        lines.append(t(lng, "movie.quality", quality=escape(movie.quality)))
    lines.append(t(lng, "movie.code", code=escape(movie.code)))
    if movie.is_serial and episodes_count:
        lines.append(t(lng, "post.episodes", count=fmt_number(episodes_count)))

    description = movie.description_for(lng)
    if description:
        snippet = escape(description)
        if len(snippet) > 420:
            snippet = snippet[:417] + "..."
        lines += ["", f"📝 {snippet}"]

    if bot_username:
        lines += ["", t(lng, "post.footer", bot=bot_username)]

    return "\n".join(lines)


def episode_caption(movie: Movie, episode, lang) -> str:
    lng = normalize_lang(lang)
    lines = [
        f"📺 <b>{escape(movie.title)}</b>",
        t(lng, "serial.episode", number=episode.episode_num),
    ]
    if episode.title:
        lines.append(escape(episode.title))
    return "\n".join(lines)


def profile_text(user: User, lang) -> str:
    lng = normalize_lang(lang)
    lines = [
        t(lng, "profile.title"),
        "━━━━━━━━━━━━━━",
        t(lng, "profile.id", id=user.tg_id),
        t(lng, "profile.name", name=escape(user.full_name or "—")),
    ]
    if user.username:
        lines.append(t(lng, "profile.username", username=escape(user.username)))
    lines.append(t(lng, "profile.registered", date=fmt_date(user.created_at)))
    if is_premium_active(user):
        lines.append(t(lng, "profile.premium_yes", date=fmt_date(user.premium_until)))
    else:
        lines.append(t(lng, "profile.premium_no"))
    lines.append(t(lng, "profile.language", lang=t(lng, f"lang.{lng.value}")))
    return "\n".join(lines)
