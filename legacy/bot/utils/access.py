"""Premium kirish huquqini tekshirish."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Episode, Movie, User
from bot.database.queries import payments as payments_q
from bot.database.queries.users import is_premium_active


async def can_access_movie(session: AsyncSession, user: User, movie: Movie) -> bool:
    if not movie.is_premium:
        return True
    if is_premium_active(user):
        return True
    return await payments_q.has_purchased_movie(session, user.id, movie.id)


async def can_access_episode(
    session: AsyncSession, user: User, movie: Movie, episode: Episode
) -> bool:
    if not (movie.is_premium or episode.is_premium):
        return True
    return await can_access_movie(session, user, movie)
