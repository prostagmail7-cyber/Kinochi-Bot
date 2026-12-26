"""Small asyncio scheduler for sponsor limits and premium expiry."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress

from aiogram import Bot

from bot.config import settings
from bot.database.engine import session_scope
from bot.database.queries import sponsors as sponsors_q
from bot.database.queries import users as users_q
from bot.services.subscription import subscription_service
from bot.utils.formatting import html

logger = logging.getLogger(__name__)


class Scheduler:
    def __init__(self, bot: Bot) -> None:
        self._bot = bot
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="background-scheduler")

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                await self._tick()
            except Exception:  # noqa: BLE001
                logger.exception("Scheduler tick failed")
            try:
                await asyncio.wait_for(
                    self._stop.wait(), timeout=settings.sponsor_check_interval
                )
            except asyncio.TimeoutError:
                continue

    async def _tick(self) -> None:
        async with session_scope() as session:
            changes = await subscription_service.refresh_limits(self._bot, session)
            expired = await users_q.expire_old_premiums(session)
            cleaned = await sponsors_q.cleanup_bot_verifications(session)

        if changes:
            text = "<b>⚠️ Sponsors auto-disabled</b>\n\n" + "\n".join(
                f"• {html(change)}" for change in changes
            )
            try:
                await self._bot.send_message(settings.owner_id, text)
            except Exception:  # noqa: BLE001
                logger.warning("Could not notify owner about sponsor auto-disable", exc_info=True)

        logger.info(
            "Scheduler tick: sponsors_changed=%s expired_vip=%s verifications_cleaned=%s",
            len(changes),
            expired,
            cleaned,
        )
