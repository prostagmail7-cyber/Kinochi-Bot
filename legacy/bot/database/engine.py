"""Async SQLAlchemy engine va session boshqaruvi."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.config import settings
from bot.database.base import Base

logger = logging.getLogger(__name__)


def _ensure_sqlite_dir() -> None:
    """SQLite ishlatilganda data/ papkasi mavjudligini ta'minlaydi."""
    db_path = settings.database_path
    if db_path is not None:
        db_path.parent.mkdir(parents=True, exist_ok=True)


_ensure_sqlite_dir()

engine = create_async_engine(
    settings.database_url,
    echo=settings.sql_echo,
    future=True,
    pool_pre_ping=not settings.is_sqlite,
)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def init_db() -> None:
    """Jadvallarni yaratadi (agar mavjud bo'lmasa)."""
    # Modellarni import qilish metadata ni to'ldiradi
    from bot.database import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tayyor: %s", settings.database_url)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI/aiogram uslubidagi session dependency."""
    async with SessionLocal() as session:
        yield session


async def dispose_engine() -> None:
    await engine.dispose()
