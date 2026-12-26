"""Idempotent startup seed data."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.models import Admin, Genre, Setting

DEFAULT_GENRES = [
    "Action",
    "Adventure",
    "Animation",
    "Comedy",
    "Crime",
    "Documentary",
    "Drama",
    "Family",
    "Fantasy",
    "Horror",
    "Mystery",
    "Romance",
    "Sci-Fi",
    "Thriller",
    "War",
    "Western",
]

DEFAULT_SETTINGS = {
    "vip_enabled": "1",
    "vip_price": settings.vip_price,
    "vip_contact": settings.contact,
    "auto_post": "0",
}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "genre"


async def seed_defaults(session: AsyncSession) -> None:
    for key, value in DEFAULT_SETTINGS.items():
        if await session.get(Setting, key) is None:
            session.add(Setting(key=key, value=value))

    existing_genres = set((await session.scalars(select(Genre.name))).all())
    for name in DEFAULT_GENRES:
        if name not in existing_genres:
            session.add(Genre(name=name, slug=_slug(name)))

    for user_id in settings.admin_id_set:
        if user_id == settings.owner_id:
            continue
        exists = await session.scalar(select(Admin.id).where(Admin.user_id == user_id))
        if exists is None:
            session.add(Admin(user_id=user_id, added_by=settings.owner_id, is_active=True))

    await session.commit()
