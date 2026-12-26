"""Presentation helpers shared by handlers, inline mode and public posts."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape

from bot.database.models import Episode, Movie, SponsorChannel, User


GENRE_NAMES = {
    "Action": "Jangari", "Adventure": "Sarguzasht", "Animation": "Multfilm",
    "Comedy": "Komediya", "Crime": "Jinoyat", "Documentary": "Hujjatli",
    "Drama": "Drama", "Family": "Oilaviy", "Fantasy": "Fentezi",
    "Horror": "Qo‘rqinchli", "Mystery": "Sirli", "Romance": "Romantika",
    "Sci-Fi": "Ilmiy fantastika", "Thriller": "Triller", "War": "Urush",
    "Western": "Vestern",
}


def genre_text(name: str) -> str:
    return GENRE_NAMES.get(name, name)


def html(value: object) -> str:
    return escape(str(value or ""))


def truncate(value: str, limit: int = 500) -> str:
    value = (value or "").strip()
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)].rstrip() + "…"


def deep_link(bot_username: str, movie_id: int) -> str:
    if not bot_username:
        return f"https://t.me/?start=movie_{movie_id}"
    return f"https://t.me/{bot_username}?start=movie_{movie_id}"


def rating_text(value: float) -> str:
    return f"{value:.1f}/10" if value else "—"


def premium_text(user: User) -> str:
    if not user.premium_active:
        return "Oddiy"
    if user.premium_until is None:
        return "VIP"
    until = user.premium_until
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return f"VIP muddati: {until:%Y-%m-%d}"


def format_dt(value: datetime | None) -> str:
    if value is None:
        return "hali yo‘q"
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.strftime("%Y-%m-%d %H:%M UTC")


def movie_type_text(movie: Movie) -> str:
    if movie.is_series:
        count = len(movie.seasons)
        suffix = f" · {count} ta fasl" if count else " · hali qismlar yo‘q"
        return f"Serial{suffix}"
    return "Kino"


def description_block(movie: Movie, limit: int = 520) -> str:
    description = truncate(movie.description or "Hali tavsif yo‘q.", limit)
    return html(description)


def movie_caption(movie: Movie, bot_username: str = "", limit: int = 520) -> str:
    genres = html(", ".join(genre_text(genre.name) for genre in movie.genres) or "—")
    lines = [
        f"<b>🎬 {html(movie.title)}</b>",
    ]
    if movie.original_title and movie.original_title.lower() != movie.title.lower():
        lines.append(f"<i>{html(movie.original_title)}</i>")
    lines.extend(
        [
            "",
            f"🆔 <b>Kodi:</b> <code>{movie.id}</code>",
            f"📅 <b>Yili:</b> {movie.year or '—'}   🌍 <b>Mamlakati:</b> {html(movie.country or '—')}",
            f"⭐ <b>Reytingi:</b> {rating_text(movie.rating)}",
            f"🎭 <b>Janrlari:</b> {genres}",
            f"🎞 <b>Turi:</b> {movie_type_text(movie)}",
        ]
    )
    if movie.is_vip:
        lines.append("🔒 <b>VIP:</b> Faqat VIP foydalanuvchilar uchun")
    lines.extend(["", description_block(movie, limit)])
    if movie.is_series:
        lines.append("")
        lines.append("📺 Quyidan fasl va qismni tanlang.")
    return "\n".join(lines)


def movie_short_line(movie: Movie) -> str:
    icon = "📺" if movie.is_series else "🎬"
    vip = " 🔒" if movie.is_vip else ""
    return (
        f"{icon} <b>#{movie.id}</b> {html(truncate(movie.title, 44))}{vip} "
        f"({movie.year or '—'}) ⭐ {rating_text(movie.rating)}"
    )


def movie_button_text(movie: Movie) -> str:
    icon = "📺" if movie.is_series else "🎬"
    vip = "🔒 " if movie.is_vip else ""
    return truncate(f"{icon} {vip}{movie.title} ({movie.year or '—'})", 58)


def episode_line(episode: Episode) -> str:
    title = f" · {html(truncate(episode.title, 38))}" if episode.title else ""
    qualities = "/".join(episode.available_qualities) or "fayl yo‘q"
    return f"<b>{episode.label}</b>{title}  <i>({qualities})</i>"


def episode_caption(movie: Movie, episode: Episode, quality: str) -> str:
    parts = [
        f"<b>🎬 {html(movie.title)}</b>",
        f"📺 <b>{episode.label}</b>"
        + (f" · {html(episode.title)}" if episode.title else ""),
        f"💎 <b>Sifati:</b> {quality}",
    ]
    if movie.is_vip:
        parts.append("🔒 VIP")
    return "\n".join(parts)


def movie_play_caption(movie: Movie, quality: str) -> str:
    return (
        f"<b>🎬 {html(movie.title)}</b>\n"
        f"📅 {movie.year or '—'} · 🌍 {html(movie.country or '—')}\n"
        f"💎 <b>Sifati:</b> {quality}"
    )


def sponsor_line(sponsor: SponsorChannel) -> str:
    status = "🟢 faol" if sponsor.is_active else "🔴 faol emas"
    limits: list[str] = []
    if sponsor.min_members:
        limits.append(f"min {sponsor.min_members} ta a’zo")
    if sponsor.expires_at:
        limits.append(f"muddat: {format_dt(sponsor.expires_at)}")
    extra = f" · {' · '.join(limits)}" if limits else ""
    return (
        f"{status} · <b>{html(sponsor.title or sponsor.chat_id)}</b>\n"
        f"   <code>{sponsor.chat_id}</code> · {sponsor.kind.value} · "
        f"{sponsor.current_members} ta a’zo{extra}"
    )


def quality_from_key(key: str) -> str | None:
    return {"480": "480p", "720": "720p", "1080": "1080p"}.get(key)


def quality_key(quality: str) -> str:
    return quality.replace("p", "")


def file_for_movie_quality(movie: Movie, quality: str) -> str | None:
    return {
        "480p": movie.file_480,
        "720p": movie.file_720,
        "1080p": movie.file_1080,
    }.get(quality)


def file_for_episode_quality(episode: Episode, quality: str) -> str | None:
    return {
        "480p": episode.file_480,
        "720p": episode.file_720,
        "1080p": episode.file_1080,
    }.get(quality)


def stats_text(data: dict, *, owner: bool = False) -> str:
    lines = [
        "<b>📊 Bot statistikasi</b>",
        "",
        f"👤 Foydalanuvchilar: <b>{data['users']:,}</b>  (bugun qo‘shilgan: {data['new_today']}, 7d: {data['new_week']})",
        f"⭐ VIP foydalanuvchilar: <b>{data['premium']:,}</b>  ·  🚫 bloklangan: {data['blocked']:,}",
        f"🎬 Kinos: <b>{data['movies']:,}</b>  ·  📺 Seriallar: <b>{data['series']:,}</b>"
        f"  ·  🎞 Qismlar: <b>{data['episodes']:,}</b>",
        f"▶️ Kino tomoshalari: <b>{data['views']:,}</b>  ·  qism tomoshalari: <b>{data['episode_views']:,}</b>",
        f"💾 Sevimlilar saves: <b>{data['saved']:,}</b>  ·  🕘 ko‘rilgan kinolar: {data['watched']:,}",
    ]
    if owner:
        lines.append(
            f"📢 Homiylar: <b>{data['sponsors']}</b>  ·  post kanallari: <b>{data['post_channels']}</b>"
        )
        lines.append(f"📨 Xabar tarqatishlar: <b>{data['broadcasts']}</b>")
    if data["top"]:
        lines.extend(["", "<b>🔥 Eng mashhur kinolar</b>"])
        for movie_id, title, views in data["top"]:
            lines.append(f"#{movie_id} {html(truncate(title, 40))} — {views:,} ta tomosha")
    return "\n".join(lines)
