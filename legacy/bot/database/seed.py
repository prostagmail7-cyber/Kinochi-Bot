"""Boshlang'ich ma'lumotlar: sozlamalar, janrlar, owner."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.engine import SessionLocal
from bot.database.models import Admin, AdminRole, Genre, Language, Setting, User

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: dict[str, str] = {
    "welcome_text_uz": (
        "👋 Assalomu alaykum!\n\n"
        "Men <b>{bot_name}</b> kinolarini Telegram orqali yuboraman.\n\n"
        "🔍 Kino nomini yozing — men uni topib beraman.\n"
        "🎬 Yoki pastdagi tugmalar orqali kinolarni ko'ring."
    ),
    "welcome_text_ru": (
        "👋 Здравствуйте!\n\n"
        "Я отправляю фильмы <b>{bot_name}</b> через Telegram.\n\n"
        "🔍 Напишите название фильма — я найду его.\n"
        "🎬 Или смотрите фильмы через кнопки ниже."
    ),
    "force_subscribe_enabled": "true",
    "force_subscribe_text_uz": (
        "📡 Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling, "
        "so'ng <b>✅ Tekshirish</b> tugmasini bosing."
    ),
    "force_subscribe_text_ru": (
        "📡 Чтобы пользоваться ботом, подпишитесь на каналы ниже, "
        "затем нажмите <b>✅ Проверить</b>."
    ),
    "search_enabled": "true",
    "premium_enabled": "true",
    "daily_bonus_enabled": "false",
    "auto_post_enabled": "false",
    "support_username": settings.support_username,
}

DEFAULT_GENRES: list[tuple[str, str, str]] = [
    ("action", "Jangari", "Боевик"),
    ("comedy", "Komediya", "Комедия"),
    ("drama", "Drama", "Драма"),
    ("horror", "Qo'rqinchli", "Ужасы"),
    ("fantasy", "Fantastika", "Фантастика"),
    ("thriller", "Triller", "Триллер"),
    ("romance", "Romantika", "Романтика"),
    ("adventure", "Sarguzasht", "Приключения"),
    ("animation", "Multfilm", "Мультфильм"),
    ("crime", "Kriminal", "Криминал"),
    ("detective", "Detektiv", "Детектив"),
    ("family", "Oilaviy", "Семейный"),
    ("history", "Tarixiy", "Исторический"),
    ("documentary", "Hujjatli", "Документальный"),
    ("anime", "Anime", "Аниме"),
]


async def _seed_settings(session: AsyncSession) -> None:
    existing = set(
        (await session.execute(select(Setting.key))).scalars().all()
    )
    for key, value in DEFAULT_SETTINGS.items():
        if key not in existing:
            session.add(Setting(key=key, value=value))


async def _seed_genres(session: AsyncSession) -> None:
    existing = set(
        (await session.execute(select(Genre.slug))).scalars().all()
    )
    for slug, name_uz, name_ru in DEFAULT_GENRES:
        if slug not in existing:
            session.add(Genre(slug=slug, name_uz=name_uz, name_ru=name_ru))


async def _seed_owner(session: AsyncSession) -> None:
    if not settings.owner_id:
        return

    user = (
        await session.execute(select(User).where(User.tg_id == settings.owner_id))
    ).scalar_one_or_none()

    if user is None:
        user = User(
            tg_id=settings.owner_id,
            full_name="Owner",
            language=Language(settings.default_language),
        )
        session.add(user)
        await session.flush()

    admin = (
        await session.execute(select(Admin).where(Admin.user_id == user.id))
    ).scalar_one_or_none()

    if admin is None:
        session.add(
            Admin(user_id=user.id, role=AdminRole.OWNER, permissions={"all": True})
        )
        logger.info("Owner yaratildi: tg_id=%s", settings.owner_id)


async def seed_defaults() -> None:
    """Bot ishga tushganda chaqiriladi (idempotent)."""
    async with SessionLocal() as session:
        try:
            await _seed_settings(session)
            await _seed_genres(session)
            await _seed_owner(session)
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception("Seed paytida xatolik")
            raise
    logger.info("Boshlang'ich ma'lumotlar tayyor")
