"""High-throughput, rate-limited broadcast with live progress."""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import suppress
from datetime import datetime, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy import update

from bot.config import settings
from bot.database.engine import session_scope
from bot.database.models import BroadcastLog, User

logger = logging.getLogger(__name__)


class RateLimiter:
    """Shared token spacing limiter; keeps the bot under Telegram's 30 xabar/soniya."""

    def __init__(self, rate: int) -> None:
        self._interval = 1.0 / max(1, rate)
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            delay = max(0.0, self._next - now)
            self._next = max(now, self._next) + self._interval
        if delay:
            await asyncio.sleep(delay)

    async def penalize(self, seconds: float) -> None:
        """Push the shared schedule back after a Telegram flood-control reply.

        All workers observe the same ``_next`` marker, so one 429 pauses the
        whole broadcast instead of letting other workers keep hammering the API.
        """
        async with self._lock:
            loop = asyncio.get_running_loop()
            self._next = max(self._next, loop.time() + seconds)


async def _deliver(
    bot: Bot,
    limiter: RateLimiter,
    user_id: int,
    source_chat_id: int,
    source_message_id: int,
) -> None:
    """Copy one message, respecting flood control with a bounded retry."""
    for attempt in range(4):
        await limiter.wait()
        try:
            await bot.copy_message(
                chat_id=user_id,
                from_chat_id=source_chat_id,
                message_id=source_message_id,
            )
            return
        except TelegramRetryAfter as error:
            if attempt >= 3:
                raise
            logger.warning(
                "Broadcast flood control: waiting %ss before retrying user %s",
                error.retry_after,
                user_id,
            )
            await limiter.penalize(error.retry_after + 0.5)


def progress_text(sent: int, failed: int, blocked: int, total: int, elapsed: float) -> str:
    processed = sent + failed + blocked
    percent = (processed / total * 100) if total else 100
    speed = processed / elapsed if elapsed > 0 else 0
    remaining = max(0, total - processed)
    eta = int(remaining / speed) if speed > 0 else 0
    bar_len = 12
    filled = int(bar_len * percent / 100)
    bar = "█" * filled + "░" * (bar_len - filled)
    return (
        "<b>📨 Xabarlar tarqatilmoqda</b>\n\n"
        f"<code>[{bar}] {percent:.1f}%</code>\n"
        f"Bajarildi: <b>{processed:,}/{total:,}</b>\n"
        f"✅ Yuborildi: {sent:,}  ·  ⚠️ Xatolar: {failed:,}  ·  🚫 Bloklangan: {blocked:,}\n"
        f"⚡ Tezlik: {speed:.1f} xabar/soniya  ·  ⏱ Qolgan vaqt: {eta}s"
    )


async def run_broadcast(
    bot: Bot,
    *,
    owner_chat_id: int,
    status_message_id: int,
    source_chat_id: int,
    source_message_id: int,
    recipients: list[int],
    owner_id: int,
) -> None:
    total = len(recipients)
    sent = failed = blocked = 0
    blocked_ids: list[int] = []
    started = time.monotonic()
    log_id: int | None = None

    async with session_scope() as session:
        log = BroadcastLog(owner_id=owner_id, total=total, status="running")
        session.add(log)
        await session.flush()
        log_id = log.id

    if total == 0:
        await _safe_edit(bot, owner_chat_id, status_message_id, "No recipients found.")
        async with session_scope() as session:
            if log_id is not None:
                log = await session.get(BroadcastLog, log_id)
                if log is not None:
                    log.status = "empty"
                    log.finished_at = datetime.now(timezone.utc)
        return

    limiter = RateLimiter(settings.broadcast_rate)
    queue: asyncio.Queue[int] = asyncio.Queue()
    for user_id in recipients:
        queue.put_nowait(user_id)

    async def worker() -> None:
        # Counter increments happen between awaits, so they are safe on the
        # single asyncio thread without an extra lock.
        nonlocal sent, failed, blocked
        while True:
            try:
                user_id = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            try:
                await _deliver(
                    bot, limiter, user_id, source_chat_id, source_message_id
                )
                sent += 1
            except TelegramForbiddenError:
                blocked += 1
                blocked_ids.append(user_id)
            except Exception:  # noqa: BLE001
                failed += 1
                logger.warning("Broadcast delivery failed for user %s", user_id, exc_info=True)
            finally:
                queue.task_done()

    async def progress_loop() -> None:
        while True:
            await asyncio.sleep(2.5)
            elapsed = time.monotonic() - started
            await _safe_edit(
                bot,
                owner_chat_id,
                status_message_id,
                progress_text(sent, failed, blocked, total, elapsed),
            )

    progress_task = asyncio.create_task(progress_loop())
    try:
        workers = [
            asyncio.create_task(worker())
            for _ in range(min(settings.broadcast_workers, max(1, settings.broadcast_rate)))
        ]
        await asyncio.gather(*workers)
    finally:
        progress_task.cancel()
        with suppress(asyncio.CancelledError):
            await progress_task

    elapsed = time.monotonic() - started
    final_text = (
        "<b>✅ Xabar tarqatish tugadi</b>\n\n"
        f"Total: <b>{total:,}</b>\n"
        f"✅ Yuborildi: <b>{sent:,}</b>\n"
        f"⚠️ Xatolar: <b>{failed:,}</b>\n"
        f"🚫 Bloklangan: <b>{blocked:,}</b>\n"
        f"⏱ Vaqt: {elapsed:.1f}s"
    )
    await _safe_edit(bot, owner_chat_id, status_message_id, final_text)

    async with session_scope() as session:
        if blocked_ids:
            await session.execute(
                update(User).where(User.id.in_(blocked_ids)).values(is_blocked=True)
            )
        if log_id is not None:
            log = await session.get(BroadcastLog, log_id)
            if log is not None:
                log.sent = sent
                log.failed = failed
                log.blocked = blocked
                log.status = "finished"
                log.finished_at = datetime.now(timezone.utc)

    logger.info(
        "Xabar tarqatish yakunlandi: total=%s sent=%s failed=%s blocked=%s in %.1fs",
        total,
        sent,
        failed,
        blocked,
        elapsed,
    )


async def _safe_edit(bot: Bot, chat_id: int, message_id: int, text: str) -> None:
    try:
        await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text)
    except Exception:  # noqa: BLE001 - progress edits are best-effort
        logger.debug("Could not update broadcast progress message", exc_info=True)
