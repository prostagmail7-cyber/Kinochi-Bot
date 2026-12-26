"""To'lovni faollashtirish — barcha provayderlar uchun yagona mantiq.

Stars, Click va Payme to'lovlari tasdiqlanganda shu funksiya chaqiriladi:
- to'lov holatini PAID ga o'tkazadi (idempotent),
- obuna bo'lsa premium beradi,
- foydalanuvchiga xabar yuboradi.
"""

from __future__ import annotations

import logging
from datetime import datetime

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import Payment, PaymentStatus, PaymentType, User
from bot.database.queries import payments as payments_q
from bot.database.queries import users as users_q
from bot.i18n import t
from bot.utils.formatting import fmt_date

logger = logging.getLogger(__name__)


async def activate_payment(
    session: AsyncSession,
    payment: Payment,
    bot: Bot | None = None,
    *,
    notify: bool = True,
) -> tuple[bool, datetime | None]:
    """To'lovni yakunlaydi.

    Qaytaradi: ``(faollashtirildi, premium_tugash_sanasi)``.
    Agar to'lov allaqachon PAID bo'lsa — ``(False, None)`` (takror hisoblanmaydi).
    """
    if payment.status == PaymentStatus.PAID:
        return False, None

    await payments_q.mark_paid(session, payment)

    user: User | None = await users_q.get_by_id(session, payment.user_id)

    until: datetime | None = None
    if payment.payment_type == PaymentType.SUBSCRIPTION and user is not None:
        days = payment.period_days or 30
        until = await users_q.grant_premium(session, user, days)

    await session.commit()

    if notify and bot is not None and user is not None:
        await _notify_user(bot, user, payment, until)

    return True, until


async def _notify_user(
    bot: Bot,
    user: User,
    payment: Payment,
    until: datetime | None,
) -> None:
    if payment.payment_type == PaymentType.SINGLE_MOVIE:
        text = t(user.language, "payment.movie_success")
    else:
        text = t(user.language, "payment.success", date=fmt_date(until))

    try:
        await bot.send_message(user.tg_id, text)
    except Exception:  # foydalanuvchi botni bloklagan bo'lishi mumkin
        logger.warning("To'lov xabarini yuborib bo'lmadi: tg_id=%s", user.tg_id)
