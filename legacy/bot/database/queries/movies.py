"""Kinolar bilan ishlash: qo'shish, qidirish, filtrlash, ko'rishlar."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Genre, Movie, MovieType, ViewLog


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def create_movie(
    session: AsyncSession,
    *,
    code: str,
    title: str,
    year: int | None = None,
    description_uz: str = "",
    description_ru: str = "",
    poster_file_id: str | None = None,
    video_file_id: str | None = None,
    trailer_file_id: str | None = None,
    movie_type: MovieType = MovieType.MOVIE,
    country: str | None = None,
    language: str | None = None,
    quality: str | None = None,
    duration: int | None = None,
    rating: float = 0.0,
    actors: str | None = None,
    director: str | None = None,
    is_premium: bool = False,
    price: int = 0,
    genres: list[Genre] | None = None,
) -> Movie:
    movie = Movie(
        code=code,
        title=title,
        year=year,
        description_uz=description_uz,
        description_ru=description_ru,
        poster_file_id=poster_file_id,
        video_file_id=video_file_id,
        trailer_file_id=trailer_file_id,
        movie_type=movie_type,
        country=country,
        language=language,
        quality=quality,
        duration=duration,
        rating=rating,
        actors=actors,
        director=director,
        is_premium=is_premium,
        price=price,
    )
    if genres:
        movie.genres = genres
    session.add(movie)
    await session.flush()
    return movie


async def get_by_id(session: AsyncSession, movie_id: int) -> Movie | None:
    return await session.get(Movie, movie_id)


async def get_by_code(session: AsyncSession, code: str) -> Movie | None:
    return (
        await session.execute(select(Movie).where(Movie.code == code))
    ).scalar_one_or_none()


async def update_movie(session: AsyncSession, movie: Movie, **fields: Any) -> Movie:
    genres = fields.pop("genres", None)
    for key, value in fields.items():
        if hasattr(movie, key):
            setattr(movie, key, value)
    if genres is not None:
        movie.genres = genres
    await session.flush()
    return movie


async def delete_movie(session: AsyncSession, movie: Movie) -> None:
    await session.delete(movie)
    await session.flush()


def _build_conditions(
    *,
    query: str | None = None,
    genre_id: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    exact_year: int | None = None,
    country: str | None = None,
    language: str | None = None,
    quality: str | None = None,
    movie_type: MovieType | None = None,
    movie_types: list[MovieType] | None = None,
    is_premium: bool | None = None,
    active_only: bool = True,
) -> list[Any]:
    conditions: list[Any] = []
    if active_only:
        conditions.append(Movie.is_active.is_(True))
    if query:
        pattern = f"%{_escape_like(query.strip())}%"
        conditions.append(
            or_(
                Movie.title.ilike(pattern, escape="\\"),
                Movie.original_title.ilike(pattern, escape="\\"),
                Movie.code == query.strip(),
            )
        )
    if genre_id is not None:
        conditions.append(Movie.genres.any(Genre.id == genre_id))
    if exact_year is not None:
        conditions.append(Movie.year == exact_year)
    if year_from is not None:
        conditions.append(Movie.year >= year_from)
    if year_to is not None:
        conditions.append(Movie.year <= year_to)
    if country:
        conditions.append(Movie.country.ilike(f"%{_escape_like(country)}%", escape="\\"))
    if language:
        conditions.append(Movie.language.ilike(f"%{_escape_like(language)}%", escape="\\"))
    if quality:
        conditions.append(Movie.quality.ilike(quality))
    if movie_type is not None:
        conditions.append(Movie.movie_type == movie_type)
    if movie_types:
        conditions.append(Movie.movie_type.in_(movie_types))
    if is_premium is not None:
        conditions.append(Movie.is_premium.is_(is_premium))
    return conditions


def _apply_sort(stmt: Select, sort: str) -> Select:
    if sort == "top":
        return stmt.order_by(Movie.views.desc(), Movie.id.desc())
    if sort == "rating":
        return stmt.order_by(Movie.rating.desc(), Movie.views.desc())
    if sort == "random":
        return stmt.order_by(func.random())
    return stmt.order_by(Movie.created_at.desc(), Movie.id.desc())


async def list_movies(
    session: AsyncSession,
    *,
    query: str | None = None,
    genre_id: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    exact_year: int | None = None,
    country: str | None = None,
    language: str | None = None,
    quality: str | None = None,
    movie_type: MovieType | None = None,
    movie_types: list[MovieType] | None = None,
    is_premium: bool | None = None,
    sort: str = "new",
    offset: int = 0,
    limit: int = 20,
    active_only: bool = True,
) -> tuple[list[Movie], int]:
    conditions = _build_conditions(
        query=query,
        genre_id=genre_id,
        year_from=year_from,
        year_to=year_to,
        exact_year=exact_year,
        country=country,
        language=language,
        quality=quality,
        movie_type=movie_type,
        movie_types=movie_types,
        is_premium=is_premium,
        active_only=active_only,
    )

    total = (
        await session.execute(
            select(func.count(Movie.id)).where(*conditions)
        )
    ).scalar_one()

    stmt = select(Movie).where(*conditions)
    stmt = _apply_sort(stmt, sort).offset(offset).limit(limit)
    items = list((await session.execute(stmt)).scalars().unique().all())
    return items, total


async def search_movies(
    session: AsyncSession, query: str, limit: int = 20
) -> list[Movie]:
    items, _ = await list_movies(session, query=query, limit=limit, sort="top")
    return items


async def similar_movies(
    session: AsyncSession, movie: Movie, limit: int = 5
) -> list[Movie]:
    genre_ids = [g.id for g in movie.genres]
    if not genre_ids:
        return []
    stmt = (
        select(Movie)
        .where(
            Movie.id != movie.id,
            Movie.is_active.is_(True),
            Movie.genres.any(Genre.id.in_(genre_ids)),
        )
        .order_by(Movie.views.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().unique().all())


async def top_movies(session: AsyncSession, limit: int = 10) -> list[Movie]:
    items, _ = await list_movies(session, sort="top", limit=limit)
    return items


async def new_movies(session: AsyncSession, limit: int = 10) -> list[Movie]:
    items, _ = await list_movies(session, sort="new", limit=limit)
    return items


async def random_movies(session: AsyncSession, limit: int = 1) -> list[Movie]:
    items, _ = await list_movies(session, sort="random", limit=limit)
    return items


async def count_movies(session: AsyncSession) -> int:
    return (
        await session.execute(select(func.count(Movie.id)))
    ).scalar_one()


async def register_view(
    session: AsyncSession,
    *,
    user_id: int,
    movie_id: int | None = None,
    episode_id: int | None = None,
) -> None:
    """Ko'rishni qayd etadi va hisoblagichni oshiradi."""
    if movie_id is not None:
        await session.execute(
            update(Movie).where(Movie.id == movie_id).values(views=Movie.views + 1)
        )
    session.add(
        ViewLog(user_id=user_id, movie_id=movie_id, episode_id=episode_id)
    )
    await session.flush()
