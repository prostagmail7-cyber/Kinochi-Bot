"""Handlerlar paketi — routerlarni markazlashtirilgan ro'yxatdan o'tkazish."""

from __future__ import annotations

from aiogram import Dispatcher


def register_routers(dp: Dispatcher) -> None:
    """Barcha routerlarni Dispatcher ga ulaydi.

    Tartib muhim: aniqroq / muhimroq routerlar yuqorida turadi.
    Keyingi bosqichlarda admin/owner routerlari search dan oldin qo'shiladi.
    """
    from bot.handlers import (
        admin,
        language,
        menu,
        movies,
        owner,
        payments,
        premium,
        search,
        serials,
        start,
        system,
    )

    dp.include_router(start.router)
    dp.include_router(language.router)
    dp.include_router(premium.router)
    dp.include_router(payments.router)
    dp.include_router(admin.router)
    dp.include_router(owner.router)
    dp.include_router(menu.router)
    dp.include_router(movies.router)
    dp.include_router(serials.router)
    dp.include_router(search.router)
    dp.include_router(system.router)
