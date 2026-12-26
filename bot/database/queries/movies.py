"""Movie catalogue queries, including all public search modes."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bot.database.models import Genre, Movie, MovieKind, movie_genres


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def get(session: AsyncSession, movie_id: int) -> Movie | None:
    return await session.get(Movie, movie_id)


async def get_detail(session: AsyncSession, movie_id: int) -> Movie | None:
    return await session.scalar(
        select(Movie)
        .where(Movie.id == movie_id)
        .options(selectinload(Movie.genres), selectinload(Movie.episodes))
    )


async def get_any(session: AsyncSession, movie_id: int) -> Movie | None:
    return await get_detail(session, movie_id)


async def search_text(
    session: AsyncSession,
    query: str,
    page: int = 0,
    per_page: int = 8,
) -> tuple[list[Movie], int]:
    query = query.strip()
    filters = [Movie.is_active.is_(True)]
    if query:
        conditions = [
            Movie.title.ilike(_like(query), escape="\\"),
            Movie.original_title.ilike(_like(query), escape="\\"),
        ]
        if query.isdigit():
            conditions.append(Movie.id == int(query))
        filters.append(or_(*conditions))

    total = int(
        (await session.scalar(select(func.count(Movie.id)).where(*filters))) or 0
    )
    rows = await session.scalars(
        select(Movie)
        .where(*filters)
        .options(selectinload(Movie.genres))
        .order_by(Movie.rating.desc(), Movie.year.desc().nullslast(), Movie.title)
        .offset(page * per_page)
        .limit(per_page)
    )
    return list(rows.all()), total


async def fuzzy_search(
    session: AsyncSession,
    query: str,
    page: int = 0,
    per_page: int = 8,
    *,
    threshold: float = 0.55,
) -> tuple[list[Movie], int]:
    """Rank titles by similarity when a literal substring search finds nothing."""
    needle = " ".join(query.lower().split())
    if not needle:
        return [], 0

    rows = await session.execute(
        select(Movie.id, Movie.title, Movie.original_title, Movie.rating, Movie.views).where(
            Movie.is_active.is_(True)
        )
    )
    scored: list[tuple[float, float, int, int]] = []
    for movie_id, title, original_title, rating, views in rows.all():
        title_norm = (title or "").lower()
        original_norm = (original_title or "").lower()
        score = max(
            SequenceMatcher(None, needle, title_norm).ratio(),
            SequenceMatcher(None, needle, original_norm).ratio(),
        )
        for candidate in (title_norm, original_norm):
            if not candidate:
                continue
            if needle in candidate:
                score = max(score, 0.95)
            else:
                words = re.findall(r"[a-z0-9]+", candidate)
                if words:
                    score = max(
                        score,
                        max(
                            SequenceMatcher(None, needle, word).ratio()
                            for word in words
                        ),
                    )
        if score >= threshold:
            scored.append((score, float(rating or 0), int(views or 0), movie_id))

    scored.sort(key=lambda item: (-item[0], -item[1], -item[2], item[3]))
    ranked_ids = [movie_id for _, _, _, movie_id in scored]
    slice_ids = ranked_ids[page * per_page : (page + 1) * per_page]
    if not slice_ids:
        return [], len(ranked_ids)

    found = await session.scalars(
        select(Movie)
        .where(Movie.id.in_(slice_ids))
        .options(selectinload(Movie.genres))
    )
    by_id = {movie.id: movie for movie in found.all()}
    return [by_id[movie_id] for movie_id in slice_ids if movie_id in by_id], len(
        ranked_ids
    )


async def browse(
    session: AsyncSession,
    *,
    genre_id: int | None = None,
    year: int | None = None,
    country: str | None = None,
    top: bool = False,
    page: int = 0,
    per_page: int = 8,
) -> tuple[list[Movie], int]:
    filters = [Movie.is_active.is_(True)]
    if genre_id is not None:
        filters.append(Movie.genres.any(Genre.id == genre_id))
    if year is not None:
        filters.append(Movie.year == year)
    if country:
        filters.append(func.lower(Movie.country) == country.lower())

    total = int(
        (await session.scalar(select(func.count(Movie.id)).where(*filters))) or 0
    )
    order = (
        (Movie.rating.desc(), Movie.views.desc(), Movie.title)
        if top
        else (Movie.created_at.desc(), Movie.id.desc())
    )
    rows = await session.scalars(
        select(Movie)
        .where(*filters)
        .options(selectinload(Movie.genres))
        .order_by(*order)
        .offset(page * per_page)
        .limit(per_page)
    )
    return list(rows.all()), total


async def random_movie(session: AsyncSession) -> Movie | None:
    return await session.scalar(
        select(Movie)
        .where(Movie.is_active.is_(True))
        .options(selectinload(Movie.genres))
        .order_by(func.random())
        .limit(1)
    )


async def list_years(session: AsyncSession) -> list[int]:
    rows = await session.scalars(
        select(Movie.year)
        .where(Movie.is_active.is_(True), Movie.year.is_not(None))
        .distinct()
        .order_by(Movie.year.desc())
    )
    return [int(year) for year in rows.all() if year is not None]


async def list_countries(session: AsyncSession) -> list[str]:
    rows = await session.scalars(
        select(Movie.country)
        .where(Movie.is_active.is_(True), Movie.country.is_not(None), Movie.country != "")
        .distinct()
        .order_by(Movie.country)
    )
    return [country for country in rows.all() if country]


async def list_genres(session: AsyncSession) -> list[Genre]:
    return list((await session.scalars(select(Genre).order_by(Genre.name))).all())


async def get_genre(session: AsyncSession, genre_id: int) -> Genre | None:
    return await session.get(Genre, genre_id)


async def resolve_genres(session: AsyncSession, names: list[str]) -> list[Genre]:
    genres: list[Genre] = []
    for raw in names:
        name = raw.strip()[:64]
        if not name:
            continue
        genre = await session.scalar(select(Genre).where(func.lower(Genre.name) == name.lower()))
        if genre is None:
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "genre"
            base = slug
            suffix = 2
            while await session.scalar(select(Genre.id).where(Genre.slug == slug)):
                slug = f"{base}-{suffix}"
                suffix += 1
            genre = Genre(name=name, slug=slug)
            session.add(genre)
            await session.flush()
        genres.append(genre)
    return genres


async def create(
    session: AsyncSession,
    *,
    genres: list[Genre] | None = None,
    **values,
) -> Movie:
    movie = Movie(**values)
    if genres is not None:
        movie.genres = list(genres)
    session.add(movie)
    await session.flush()
    return movie


async def set_genres(
    session: AsyncSession, movie: Movie, genres: list[Genre]
) -> None:
    """Replace genres without triggering a lazy load in async context."""
    await session.execute(
        sa_delete(movie_genres).where(movie_genres.c.movie_id == movie.id)
    )
    if genres:
        await session.execute(
            insert(movie_genres),
            [
                {"movie_id": movie.id, "genre_id": genre.id}
                for genre in genres
                if genre.id is not None
            ],
        )
    if movie.id is not None:
        session.expire(movie, ["genres"])


async def delete(session: AsyncSession, movie: Movie) -> None:
    await session.delete(movie)


async def admin_list(session: AsyncSession, page: int = 0, per_page: int = 10) -> tuple[list[Movie], int]:
    total = int((await session.scalar(select(func.count(Movie.id)))) or 0)
    rows = await session.scalars(
        select(Movie)
        .options(selectinload(Movie.genres), selectinload(Movie.episodes))
        .order_by(Movie.id.desc())
        .offset(page * per_page)
        .limit(per_page)
    )
    return list(rows.all()), total


async def increment_views(session: AsyncSession, movie_id: int) -> None:
    await session.execute(update(Movie).where(Movie.id == movie_id).values(views=Movie.views + 1))


async def count_by_kind(session: AsyncSession) -> dict[str, int]:
    rows = await session.execute(
        select(Movie.kind, func.count(Movie.id)).group_by(Movie.kind)
    )
    result = {MovieKind.MOVIE.value: 0, MovieKind.SERIES.value: 0}
    for kind, count in rows.all():
        result[getattr(kind, "value", str(kind))] = int(count)
    return result
