"""SQLite bazasidagi ma'lumotlarni PostgreSQL ga ko'chirish.

Foydalanish (botni to'xtatgandan keyin)::

    python scripts/migrate_sqlite_to_postgres.py \
        --source "sqlite+aiosqlite:///./data/movies.db" \
        --target "postgresql+asyncpg://user:pass@host:5432/kino" \
        --truncate

Diqqat:
- ``--truncate`` berilsa, maqsad bazadagi barcha jadvallar tozalanadi.
- Jadvallar tashqi kalit tartibida ko'chiriladi.
- Postgres identifikator (SERIAL) ketma-ketliklari avtomatik tiklanadi.
- SQLite dagi naive datetime lar UTC deb hisoblanadi.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import (  # noqa: E402
    Integer,
    Table,
    func,
    insert,
    select,
    text,
)
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine  # noqa: E402

from bot.database import models  # noqa: E402,F401  (metadata ni to'ldiradi)
from bot.database.base import Base  # noqa: E402

DEFAULT_SOURCE = "sqlite+aiosqlite:///./data/movies.db"


def prepare_value(value: Any) -> Any:
    """SQLite naive datetime ni Postgres uchun UTC aware ga aylantiradi."""
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _is_integer_pk(column) -> bool:
    return bool(column.primary_key) and isinstance(column.type, Integer)


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


async def _row_count(engine: AsyncEngine, table: Table) -> int:
    async with engine.connect() as conn:
        return int(
            (await conn.execute(select(func.count()).select_from(table))).scalar_one()
        )


async def _reset_sequence(conn, table: Table, column) -> None:
    """Postgres SERIAL ketma-ketligini MAX(id) ga moslaydi."""
    max_value = (
        await conn.execute(select(func.max(column)).select_from(table))
    ).scalar_one()
    if max_value is None:
        return
    sequence = (
        await conn.execute(
            text("SELECT pg_get_serial_sequence(:table, :column)"),
            {"table": table.name, "column": column.name},
        )
    ).scalar_one()
    if not sequence:
        return
    await conn.execute(
        text("SELECT setval(:sequence, :value, true)"),
        {"sequence": sequence, "value": int(max_value)},
    )


async def _truncate_target(engine: AsyncEngine) -> None:
    names = ", ".join(_quote(table.name) for table in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE TABLE {names} RESTART IDENTITY CASCADE"))


def _validate_urls(source: str, target: str) -> None:
    if source == target:
        raise SystemExit("Xato: source va target bir xil bo'lishi mumkin emas.")
    if not target.startswith(("postgresql", "postgres")):
        raise SystemExit(
            "Xato: target PostgreSQL bo'lishi kerak "
            "(postgresql+asyncpg://user:pass@host:5432/db)."
        )
    if not source.startswith(("sqlite", "postgresql", "postgres")):
        raise SystemExit("Xato: source SQLite yoki PostgreSQL bo'lishi kerak.")


async def migrate(
    source_url: str,
    target_url: str,
    *,
    truncate: bool = False,
    batch_size: int = 500,
    dry_run: bool = False,
) -> dict[str, int]:
    """Ma'lumotlarni ko'chiradi va jadval -> qatorlar sonini qaytaradi."""
    _validate_urls(source_url, target_url)

    source = create_async_engine(source_url, future=True)
    target: AsyncEngine | None = None
    if not dry_run:
        target = create_async_engine(target_url, future=True, pool_pre_ping=True)
    counts: dict[str, int] = {}

    try:
        if target is not None:
            async with target.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            if truncate:
                await _truncate_target(target)

        for table in Base.metadata.sorted_tables:
            async with source.connect() as conn:
                result = await conn.execute(select(table))
                rows = [dict(row._mapping) for row in result]

            counts[table.name] = len(rows)
            if target is None or not rows:
                continue

            prepared = [
                {key: prepare_value(value) for key, value in row.items()}
                for row in rows
            ]
            async with target.begin() as conn:
                for start in range(0, len(prepared), batch_size):
                    batch = prepared[start : start + batch_size]
                    await conn.execute(insert(table), batch)

        if target is not None:
            async with target.begin() as conn:
                for table in Base.metadata.sorted_tables:
                    for column in table.primary_key.columns:
                        if _is_integer_pk(column):
                            await _reset_sequence(conn, table, column)

        return counts
    finally:
        await source.dispose()
        if target is not None:
            await target.dispose()


async def _amain(args: argparse.Namespace) -> None:
    counts = await migrate(
        args.source,
        args.target,
        truncate=args.truncate,
        batch_size=args.batch,
        dry_run=args.dry_run,
    )
    total = sum(counts.values())
    print(
        ("DRY-RUN: " if args.dry_run else "")
        + f"{len(counts)} jadval, {total} qator"
    )
    for name, count in counts.items():
        print(f"  {name}: {count}")
    if not args.dry_run:
        print("Ko'chirish yakunlandi. Botni PostgreSQL bilan ishga tushiring.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="SQLite -> PostgreSQL ma'lumot ko'chirish"
    )
    parser.add_argument(
        "--source",
        default=DEFAULT_SOURCE,
        help=f"Manba URL (default: {DEFAULT_SOURCE})",
    )
    parser.add_argument(
        "--target",
        required=True,
        help="Maqsad PostgreSQL URL (postgresql+asyncpg://...)",
    )
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Maqsad jadvallarni avval tozalash (RESTART IDENTITY CASCADE)",
    )
    parser.add_argument(
        "--batch",
        type=int,
        default=500,
        help="Bir martada yoziladigan qatorlar soni (default: 500)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Faqat qatorlar sonini ko'rsatish, yozmaslik",
    )
    args = parser.parse_args()
    asyncio.run(_amain(args))


if __name__ == "__main__":
    main()
