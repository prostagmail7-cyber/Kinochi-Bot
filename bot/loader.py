"""Bot and dispatcher factories."""

from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import settings
from bot.handlers import register_routers
from bot.middlewares import (
    DbSessionMiddleware,
    ErrorMiddleware,
    SubscriptionMiddleware,
    ThrottlingMiddleware,
    UserMiddleware,
)


def create_bot() -> Bot:
    return Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())

    # Order: Error -> DB session -> User -> Throttling -> Subscription.
    # Throttling sits after User so DB-granted admins are exempt too.
    dp.update.outer_middleware(ErrorMiddleware())
    dp.update.middleware(DbSessionMiddleware())
    dp.update.middleware(UserMiddleware())
    dp.update.middleware(ThrottlingMiddleware())
    dp.update.middleware(SubscriptionMiddleware())

    register_routers(dp)
    return dp
