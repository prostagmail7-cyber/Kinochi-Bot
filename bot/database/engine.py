"""Async engine, session factory and startup helpers."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from sqlalchemy import event, inspect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.config import settings
from bot.database.base import Base

logger = logging.getLogger(__name__)

if settings.database_path is not None:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)

engine = create_async_engine(
    settings.sqlalchemy_url,
    echo=settings.sql_echo,
    pool_pre_ping=not settings.is_sqlite,
    pool_recycle=1800 if not settings.is_sqlite else -1,
)

if settings.is_sqlite:

    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=30000")
        finally:
            cursor.close()


SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


def _check_schema(sync_connection) -> None:
    """Refuse to run against the legacy bot schema without an explicit migration."""
    inspector = inspect(sync_connection)
    tables = set(inspector.get_table_names())
    if "users" in tables:
        columns = {column["name"] for column in inspector.get_columns("users")}
        if "id" not in columns or "tg_id" in columns:
            raise RuntimeError(
                "The configured database uses the legacy bot schema. "
                "Point DATABASE_URL at a fresh database (for example "
                "sqlite+aiosqlite:///./data/moviebot.db) or migrate the old data."
            )


async def init_db() -> None:
    from bot.database import models  # register ORM metadata before create_all

    logger.debug("ORM metadata registered from %s", models.__name__)
    async with engine.begin() as connection:
        await connection.run_sync(_check_schema)
        await connection.run_sync(Base.metadata.create_all)
    logger.info("Database schema is ready (%s)", "SQLite" if settings.is_sqlite else "PostgreSQL")


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Independent session for background jobs and services."""
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def dispose_engine() -> None:
    await engine.dispose()
