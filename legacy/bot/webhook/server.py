"""Click/Payme to'lov webhook serveri (aiohttp)."""

from __future__ import annotations

import logging

from aiogram import Bot
from aiohttp import web

from bot.config import settings
from bot.webhook import click, payme

logger = logging.getLogger(__name__)


async def _health(request: web.Request) -> web.Response:
    return web.json_response(
        {
            "status": "ok",
            "click": settings.click_enabled,
            "payme": settings.payme_enabled,
        }
    )


def create_app(bot: Bot) -> web.Application:
    app = web.Application()

    app["bot"] = bot

    app.router.add_get("/", _health)
    app.router.add_get("/health", _health)
    app.router.add_post("/click/prepare", click.handle_prepare)
    app.router.add_post("/click/complete", click.handle_complete)
    app.router.add_post("/payme", payme.handle)

    return app


async def start_payment_webhook(bot: Bot) -> web.AppRunner:
    """Serverni ishga tushirib, AppRunner qaytaradi."""
    app = create_app(bot)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()

    site = web.TCPSite(
        runner,
        host=settings.payments_webhook_host,
        port=settings.effective_payments_webhook_port,
    )
    await site.start()

    logger.info(
        "To'lov webhooki ishga tushdi: http://%s:%s (click=%s, payme=%s)",
        settings.payments_webhook_host,
        settings.effective_payments_webhook_port,
        settings.click_enabled,
        settings.payme_enabled,
    )
    return runner


async def stop_payment_webhook(runner: web.AppRunner | None) -> None:
    if runner is not None:
        await runner.cleanup()
        logger.info("To'lov webhooki to'xtatildi")
