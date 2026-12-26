"""Subscription prompt keyboard."""

from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup

from bot.database.models import SponsorChannel
from bot.services.subscription import SubscriptionService


def subscription_keyboard(sponsors: list[SponsorChannel]) -> InlineKeyboardMarkup:
    return SubscriptionService.join_markup(sponsors)
