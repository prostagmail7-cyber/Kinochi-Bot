"""Mandatory subscription checks with cached results and auto-disable limits."""

from __future__ import annotations

import logging
import time
from datetime import timezone
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.base import utcnow
from bot.database.models import SponsorChannel, SponsorKind
from bot.database.queries import sponsors as sponsors_q

logger = logging.getLogger(__name__)

_SUBSCRIBED = {"creator", "administrator", "member"}


def _aware(value):
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class SubscriptionService:
    def __init__(self) -> None:
        self._cache: dict[tuple[int, int], float] = {}

    async def missing_sponsors(
        self,
        bot: Bot,
        session: AsyncSession,
        user_id: int,
        *,
        use_cache: bool = True,
    ) -> list[SponsorChannel]:
        sponsors = await sponsors_q.list_active(session)
        missing: list[SponsorChannel] = []
        now = time.monotonic()

        for sponsor in sponsors:
            if sponsor.is_expired:
                continue
            if sponsor.kind == SponsorKind.BOT:
                if not await sponsors_q.is_bot_subscription_valid(
                    session, sponsor.id, user_id
                ):
                    missing.append(sponsor)
                continue

            key = (user_id, sponsor.id)
            cached_until = self._cache.get(key)
            if use_cache and cached_until is not None and cached_until > now:
                continue

            try:
                member = await bot.get_chat_member(sponsor.chat_id, user_id)
            except (TelegramBadRequest, TelegramForbiddenError) as error:
                # Do not lock every user out because the bot lost admin rights.
                logger.warning(
                    "Subscription check failed for chat=%s user=%s: %s",
                    sponsor.chat_id,
                    user_id,
                    error,
                )
                continue

            status = getattr(member.status, "value", member.status)
            subscribed = status in _SUBSCRIBED or (
                status == "restricted" and bool(getattr(member, "is_member", False))
            )
            if subscribed:
                self._cache[key] = now + settings.subscription_cache_ttl
            else:
                missing.append(sponsor)
        return missing

    def invalidate_user(self, user_id: int) -> None:
        for key in [key for key in self._cache if key[0] == user_id]:
            self._cache.pop(key, None)

    @staticmethod
    def join_markup(sponsors: list[SponsorChannel]) -> InlineKeyboardMarkup:
        rows: list[list[InlineKeyboardButton]] = []
        for sponsor in sponsors:
            if sponsor.kind == SponsorKind.BOT and sponsor.url in {"https://t.me/", ""}:
                continue
            label = f"📢 {sponsor.title or sponsor.chat_id}"
            rows.append([InlineKeyboardButton(text=label[:64], url=sponsor.url)])
        rows.append(
            [
                InlineKeyboardButton(
                    text="✅ A’zo bo‘ldim — tekshirish", callback_data="sub:check"
                )
            ]
        )
        return InlineKeyboardMarkup(inline_keyboard=rows)

    @staticmethod
    def join_text(sponsors: list[SponsorChannel]) -> str:
        lines = [
            "<b>🔐 Obuna bo‘lish kerak</b>",
            "",
            "Botdan foydalanish uchun quyidagi kanallarga a’zo bo‘ling:",
            "",
        ]
        for sponsor in sponsors:
            lines.append(f"• {escape(sponsor.title or str(sponsor.chat_id))}")
        lines.extend(
            [
                "",
                "A’zo bo‘lgach, <b>✅ A’zo bo‘ldim — tekshirish</b> tugmasini bosing.",
            ]
        )
        return "\n".join(lines)

    async def refresh_limits(self, bot: Bot, session: AsyncSession) -> list[str]:
        """Disable sponsors that expired, fell below the member limit, or lost the bot."""
        changes: list[str] = []
        now = utcnow()
        for sponsor in await sponsors_q.list_active(session):
            reason: str | None = None
            expires = _aware(sponsor.expires_at)
            if expires is not None and expires <= now:
                reason = "expiration date reached"

            if sponsor.kind != SponsorKind.BOT:
                try:
                    member = await bot.get_chat_member(sponsor.chat_id, bot.id)
                    status = getattr(member.status, "value", member.status)
                    if status not in {"administrator", "creator"}:
                        reason = "bot is not an administrator"
                except (TelegramBadRequest, TelegramForbiddenError) as error:
                    reason = f"chat unavailable ({error.__class__.__name__})"

                try:
                    count = await bot.get_chat_member_count(sponsor.chat_id)
                    sponsor.current_members = count
                    if sponsor.min_members and count < sponsor.min_members:
                        reason = (
                            f"member count {count} is below the minimum {sponsor.min_members}"
                        )
                except (TelegramBadRequest, TelegramForbiddenError) as error:
                    logger.warning("Member count failed for %s: %s", sponsor.chat_id, error)

            sponsor.last_checked_at = now
            if reason:
                sponsor.is_active = False
                changes.append(f"{sponsor.title or sponsor.chat_id}: {reason}")
                logger.warning("Sponsor auto-disabled: %s", changes[-1])

        await session.flush()
        return changes


subscription_service = SubscriptionService()
