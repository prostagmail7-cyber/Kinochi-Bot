"""Owner-only routers."""

from aiogram import Router

from bot.handlers.owner.admins import router as admins_router
from bot.handlers.owner.broadcast import router as broadcast_router
from bot.handlers.owner.channels import router as channels_router
from bot.handlers.owner.panel import router as panel_router
from bot.handlers.owner.vip import router as vip_router

router = Router(name="owner")
router.include_router(panel_router)
router.include_router(channels_router)
router.include_router(admins_router)
router.include_router(vip_router)
router.include_router(broadcast_router)
