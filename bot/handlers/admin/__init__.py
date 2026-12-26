"""Admin paneli routers."""

from aiogram import Router

from bot.handlers.admin.episodes import router as episodes_router
from bot.handlers.admin.movies import router as movies_router
from bot.handlers.admin.panel import router as panel_router

router = Router(name="admin")
router.include_router(panel_router)
router.include_router(movies_router)
router.include_router(episodes_router)
