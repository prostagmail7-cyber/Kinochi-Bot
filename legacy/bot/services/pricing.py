"""Narxlar va to'lov provayderlari sozlamalari."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.models import Movie
from bot.database.queries import settings as settings_q

# Telegram Stars narxlari (owner keyin o'zgartirishi mumkin)
DEFAULT_STARS_1M = 75
DEFAULT_STARS_3M = 200
DEFAULT_STARS_MOVIE = 25

SUBSCRIPTION_DAYS = {"sub1m": 30, "sub3m": 90}


@dataclass(slots=True)
class Prices:
    price_1m: int
    price_3m: int
    movie_price: int
    stars_1m: int
    stars_3m: int
    stars_movie: int


async def get_prices(session: AsyncSession, movie: Movie | None = None) -> Prices:
    price_1m = await settings_q.get_int(session, "price_1m", settings.price_1m)
    price_3m = await settings_q.get_int(session, "price_3m", settings.price_3m)
    default_movie = await settings_q.get_int(
        session, "default_movie_price", settings.default_movie_price
    )
    stars_1m = await settings_q.get_int(session, "stars_price_1m", DEFAULT_STARS_1M)
    stars_3m = await settings_q.get_int(session, "stars_price_3m", DEFAULT_STARS_3M)
    stars_movie = await settings_q.get_int(
        session, "stars_price_movie", DEFAULT_STARS_MOVIE
    )

    movie_price = default_movie
    if movie is not None and movie.price:
        movie_price = movie.price

    return Prices(
        price_1m=price_1m,
        price_3m=price_3m,
        movie_price=movie_price,
        stars_1m=stars_1m,
        stars_3m=stars_3m,
        stars_movie=stars_movie,
    )


def available_providers() -> dict[str, bool]:
    """Qaysi to'lov usullari sozlangan."""
    return {
        "stars": settings.stars_enabled,
        "click": settings.click_enabled
        and bool(settings.click_service_id and settings.click_merchant_id),
        "payme": settings.payme_enabled and bool(settings.payme_merchant_id),
    }


async def is_premium_enabled(session: AsyncSession) -> bool:
    return await settings_q.get_bool(session, "premium_enabled", default=True)
