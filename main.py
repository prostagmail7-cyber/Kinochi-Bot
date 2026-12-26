"""Production entry point for the Telegram movie bot.

Run locally or in a container with:

    python main.py

The bot uses long polling, so it works behind Render/Railway without a public
webhook. An aiohttp server exposes ``/health`` for uptime monitors and
``POST /sponsor/verify`` for partner-bot subscription checks.
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.types import BotCommand

from bot.config import settings
from bot.database.engine import dispose_engine, init_db, session_scope
from bot.database.seed import seed_defaults
from bot.loader import create_bot, create_dispatcher
from bot.logging_config import setup_logging
from bot.services.media import validate_db_channel
from bot.services.scheduler import Scheduler
from bot.web.server import start_web_server, stop_web_server

logger = logging.getLogger(__name__)

COMMANDS = [
    BotCommand(command="start", description="Bosh menyu"),
    BotCommand(command="search", description="Nom yoki kod orqali qidirish"),
    BotCommand(command="top", description="Eng yuqori reytingli kinolar"),
    BotCommand(command="random", description="Tasodifiy kino"),
    BotCommand(command="saved", description="Sevimlilaringiz"),
    BotCommand(command="history", description="Tomosha tarixi"),
    BotCommand(command="channels", description="Majburiy kanallar"),
    BotCommand(command="settings", description="Menyu va VIP sozlamalari"),
    BotCommand(command="help", description="Yordam"),
    BotCommand(command="id", description="Telegram ID raqamingiz"),
    BotCommand(command="cancel", description="Joriy amalni bekor qilish"),
    BotCommand(command="admin", description="Admin paneli"),
    BotCommand(command="owner", description="Bot egasi paneli"),
]


async def prepare(bot: Bot, dp) -> None:
    me = await bot.get_me()
    bot.username = me.username or ""
    dp.workflow_data["bot_username"] = me.username or ""
    dp.workflow_data["bot_name"] = me.first_name or "Kino bot"
    logger.info("Connected as @%s (id=%s)", me.username, me.id)

    await init_db()
    async with session_scope() as session:
        await seed_defaults(session)
        logger.info("Seed data and settings are ready")

    if not settings.db_channel_id:
        logger.warning(
            "DB_CHANNEL_ID is not set. Uploaded files will use direct file_ids; "
            "configure a private channel for production reliability."
        )
    else:
        logger.info("Media storage: %s", await validate_db_channel(bot))

    try:
        await bot.set_my_commands(COMMANDS)
    except Exception:  # noqa: BLE001 - command registration is not critical
        logger.warning("Could not register bot commands", exc_info=True)


async def run() -> None:
    setup_logging()
    settings.validate_runtime()

    bot = create_bot()
    dp = create_dispatcher()
    scheduler = Scheduler(bot)
    web_runner = None

    try:
        await prepare(bot, dp)
        web_runner = await start_web_server(bot)
        scheduler.start()
        logger.info("Polling started")
        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
            drop_pending_updates=False,
        )
    finally:
        logger.info("Shutting down…")
        await scheduler.stop()
        await stop_web_server(web_runner)
        await dispose_engine()
        await bot.session.close()
        logger.info("Bot stopped")


def main() -> None:
    try:
        asyncio.run(run())
    except (KeyboardInterrupt, SystemExit):
        pass


if __name__ == "__main__":
    main()
