"""Router registration. Order matters: specific/stateful routers first."""

from __future__ import annotations

from aiogram import Dispatcher


def register_routers(dp: Dispatcher) -> None:
    from bot.handlers.admin import router as admin_router
    from bot.handlers.library import router as library_router
    from bot.handlers.menu import router as menu_router
    from bot.handlers.movies import router as movies_router
    from bot.handlers.owner import router as owner_router
    from bot.handlers.search import router as search_router
    from bot.handlers.series import router as series_router
    from bot.handlers.settings import router as settings_router
    from bot.handlers.start import router as start_router
    from bot.handlers.subscription import router as subscription_router
    from bot.handlers.inline import router as inline_router

    # Owner/admin panels and FSM forms must see updates before generic text search.
    dp.include_router(owner_router)
    dp.include_router(admin_router)
    dp.include_router(start_router)
    dp.include_router(subscription_router)
    dp.include_router(menu_router)
    dp.include_router(settings_router)
    dp.include_router(library_router)
    dp.include_router(series_router)
    dp.include_router(movies_router)
    dp.include_router(search_router)
    dp.include_router(inline_router)
