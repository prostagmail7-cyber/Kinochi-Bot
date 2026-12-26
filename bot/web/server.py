"""aiohttp server: Render health checks plus optional bot-sponsor verification."""

from __future__ import annotations

import hmac
import logging
import time
from datetime import datetime, timezone

from aiogram import Bot
from aiohttp import ContentTypeError, web
from sqlalchemy import text

from bot.config import settings
from bot.database.engine import session_scope
from bot.database.models import SponsorKind
from bot.database.queries import sponsors as sponsors_q

logger = logging.getLogger(__name__)
_STARTED = time.monotonic()


async def _health(_request: web.Request) -> web.Response:
    payload = {
        "status": "ok",
        "service": "telegram-movie-bot",
        "uptime_seconds": int(time.monotonic() - _STARTED),
        "time": datetime.now(timezone.utc).isoformat(),
    }
    try:
        async with session_scope() as session:
            await session.execute(text("SELECT 1"))
    except Exception as error:  # noqa: BLE001
        logger.error("Health check DB failure: %s", error)
        payload["status"] = "degraded"
        return web.json_response(payload, status=503)
    return web.json_response(payload)


async def _root(_request: web.Request) -> web.Response:
    return web.json_response({"service": "telegram-movie-bot", "health": "/health"})


async def _sponsor_verify(request: web.Request) -> web.Response:
    """Partner bots may confirm that a user started them.

    POST JSON: {"sponsor_id": 1, "user_id": 123, "secret": "...", "hours": 24}
    """
    try:
        payload = await request.json()
        sponsor_id = int(payload["sponsor_id"])
        user_id = int(payload["user_id"])
        secret = str(payload.get("secret", ""))
        hours = int(payload.get("hours", 24))
    except (KeyError, TypeError, ValueError, ContentTypeError):
        return web.json_response({"ok": False, "error": "invalid payload"}, status=400)

    async with session_scope() as session:
        sponsor = await sponsors_q.get(session, sponsor_id)
        if sponsor is None or sponsor.kind != SponsorKind.BOT or not sponsor.is_active:
            return web.json_response({"ok": False, "error": "sponsor not found"}, status=404)

        expected = sponsor.verification_secret or settings.sponsor_verify_secret
        if not expected or not hmac.compare_digest(
            str(expected).encode("utf-8"), secret.encode("utf-8")
        ):
            return web.json_response({"ok": False, "error": "invalid secret"}, status=403)

        await sponsors_q.verify_bot_subscription(session, sponsor_id, user_id, hours)
    return web.json_response({"ok": True})


async def start_web_server(bot: Bot) -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", _root)
    app.router.add_get("/health", _health)
    app.router.add_get("/healthz", _health)
    app.router.add_post("/sponsor/verify", _sponsor_verify)

    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, settings.web_host, settings.effective_web_port)
    await site.start()
    logger.info(
        "Health server listening on http://%s:%s/health (bot @%s)",
        settings.web_host,
        settings.effective_web_port,
        getattr(bot, "username", "unknown"),
    )
    return runner


async def stop_web_server(runner: web.AppRunner | None) -> None:
    if runner is not None:
        await runner.cleanup()
