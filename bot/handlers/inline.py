"""Inline mode: share formatted movie cards in any chat."""

from __future__ import annotations

from aiogram import Router
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultCachedPhoto,
    InputTextMessageContent,
)
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Movie
from bot.database.queries import movies as movies_q
from bot.utils.formatting import deep_link, movie_caption, truncate

router = Router(name="inline")


def _markup(bot_username: str, movie: Movie) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="▶️ Botda ochish",
                    url=deep_link(bot_username, movie.id),
                )
            ]
        ]
    )


def _result(movie: Movie, bot_username: str):
    caption = movie_caption(movie, bot_username, limit=220)
    description = (
        f"#{movie.id} · {movie.year or '—'} · {movie.country or '—'} · "
        f"⭐ {movie.rating:.1f}/10"
    )
    markup = _markup(bot_username, movie)
    if movie.poster_file_id:
        return InlineQueryResultCachedPhoto(
            id=f"m{movie.id}",
            photo_file_id=movie.poster_file_id,
            title=f"{movie.title} (#{movie.id})",
            description=description,
            caption=caption,
            parse_mode="HTML",
            reply_markup=markup,
        )
    return InlineQueryResultArticle(
        id=f"m{movie.id}",
        title=truncate(f"#{movie.id} · {movie.title}", 70),
        description=description,
        input_message_content=InputTextMessageContent(
            message_text=caption,
            parse_mode="HTML",
            disable_web_page_preview=True,
        ),
        reply_markup=markup,
    )


@router.inline_query()
async def inline_search(
    inline_query: InlineQuery,
    session: AsyncSession,
    bot_username: str = "",
) -> None:
    query = (inline_query.query or "").strip()[:100]
    movies: list[Movie] = []

    if query:
        if query.isdigit():
            exact = await movies_q.get_detail(session, int(query))
            if exact is not None and exact.is_active:
                movies.append(exact)
        results, _ = await movies_q.search_text(session, query, page=0, per_page=20)
        seen = {movie.id for movie in movies}
        movies.extend(movie for movie in results if movie.id not in seen)
    else:
        movies, _ = await movies_q.browse(session, top=True, page=0, per_page=20)

    results = [_result(movie, bot_username) for movie in movies[:50]]
    if not results:
        await inline_query.answer(
            [],
            cache_time=5,
            is_personal=True,
            switch_pm_text="Natija yo‘q — botni oching",
            switch_pm_parameter="search",
        )
        return

    await inline_query.answer(
        results,
        cache_time=5,
        is_personal=True,
        switch_pm_text="Kino botini ochish",
        switch_pm_parameter="start",
    )
