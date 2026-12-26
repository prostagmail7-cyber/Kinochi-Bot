"""Bot va Dispatcher ni yaratish, middleware va routerlarni ulash."""

from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import settings


def create_bot() -> Bot:
    return Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def setup_middlewares(dp: Dispatcher) -> None:
    """Tartib muhim: birinchi qo'shilgan — eng tashqi qatlam."""
    from bot.middlewares import (
        DbSessionMiddleware,
        ErrorMiddleware,
        I18nMiddleware,
        SubscriptionMiddleware,
        ThrottlingMiddleware,
        UserMiddleware,
    )

    dp.update.outer_middleware(ErrorMiddleware())
    dp.update.outer_middleware(ThrottlingMiddleware())
    dp.update.outer_middleware(DbSessionMiddleware())
    dp.update.outer_middleware(UserMiddleware())
    dp.update.outer_middleware(I18nMiddleware())
    dp.update.outer_middleware(SubscriptionMiddleware())


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    setup_middlewares(dp)

    from bot.handlers import register_routers

    register_routers(dp)
    return dp
