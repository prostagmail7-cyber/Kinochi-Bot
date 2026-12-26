"""To'lovlar: Telegram Stars, Click, Payme."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.models import (
    Movie,
    PaymentProvider,
    PaymentType,
    User,
)
from bot.database.queries import movies as movies_q
from bot.database.queries import payments as payments_q
from bot.i18n import t
from bot.keyboards.callbacks import PayCB
from bot.keyboards.inline import back_to_menu_kb
from bot.services.activation import activate_payment
from bot.services.pricing import SUBSCRIPTION_DAYS, get_prices
from bot.utils.formatting import fmt_price

logger = logging.getLogger(__name__)

router = Router(name="payments")


# ------------------------------------------------------------------
#  Yordamchilar
# ------------------------------------------------------------------
def _parse_stars_payload(payload: str) -> dict | None:
    parts = payload.split("|")
    if len(parts) != 4 or parts[0] != "stars":
        return None
    try:
        return {
            "kind": parts[1],
            "movie_id": int(parts[2] or 0),
            "user_id": int(parts[3]),
        }
    except ValueError:
        return None


def _click_url(payment_id: int, amount: int) -> str | None:
    if not (settings.click_service_id and settings.click_merchant_id):
        return None
    return (
        "https://my.click.uz/services/pay"
        f"?service_id={settings.click_service_id}"
        f"&merchant_id={settings.click_merchant_id}"
        f"&amount={amount}"
        f"&transaction_param={payment_id}"
    )


def _payme_url(payment_id: int, amount: int, lang) -> str | None:
    if not settings.payme_merchant_id:
        return None
    locale = getattr(lang, "value", "uz")
    return (
        "https://checkout.payme.uz/"
        f"?m={settings.payme_merchant_id}"
        f"&ac.order_id={payment_id}"
        f"&a={amount * 100}"
        f"&l={locale}"
    )


def _period_label(kind: str, lang, movie: Movie | None = None) -> str:
    if kind == "sub1m":
        return "1 oy" if getattr(lang, "value", "uz") == "uz" else "1 месяц"
    if kind == "sub3m":
        return "3 oy" if getattr(lang, "value", "uz") == "uz" else "3 месяца"
    return movie.title if movie else "film"


# ------------------------------------------------------------------
#  Provayder tanlash
# ------------------------------------------------------------------
@router.callback_query(PayCB.filter())
async def choose_provider(
    callback: CallbackQuery,
    callback_data: PayCB,
    session: AsyncSession,
    user: User,
    lang,
    bot,
) -> None:
    kind = callback_data.kind
    movie: Movie | None = None

    if kind == "movie":
        movie = await movies_q.get_by_id(session, callback_data.movie_id)
        if movie is None:
            await callback.answer(t(lang, "movie.not_available"), show_alert=True)
            return

    prices = await get_prices(session, movie)

    if kind == "sub1m":
        amount, stars = prices.price_1m, prices.stars_1m
        days, payment_type = SUBSCRIPTION_DAYS["sub1m"], PaymentType.SUBSCRIPTION
    elif kind == "sub3m":
        amount, stars = prices.price_3m, prices.stars_3m
        days, payment_type = SUBSCRIPTION_DAYS["sub3m"], PaymentType.SUBSCRIPTION
    elif kind == "movie":
        amount, stars = prices.movie_price, prices.stars_movie
        days, payment_type = 0, PaymentType.SINGLE_MOVIE
    else:
        await callback.answer(t(lang, "errors.generic"), show_alert=True)
        return

    provider = callback_data.provider

    # ---------- Telegram Stars ----------
    if provider == "stars":
        if not settings.stars_enabled or stars <= 0:
            await callback.answer(
                t(lang, "payment.not_configured"), show_alert=True
            )
            return

        payload = f"stars|{kind}|{movie.id if movie else 0}|{user.tg_id}"
        title = t(lang, "payment.invoice_title")
        description = t(
            lang,
            "payment.invoice_desc",
            period=_period_label(kind, lang, movie),
        )
        try:
            link = await bot.create_invoice_link(
                title=title,
                description=description,
                payload=payload,
                provider_token="",
                currency="XTR",
                prices=[LabeledPrice(label=title, amount=stars)],
            )
        except Exception:
            logger.exception("Stars invoice yaratishda xatolik")
            await callback.answer(t(lang, "errors.generic"), show_alert=True)
            return

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=t(lang, "payment.open_link"), url=link)],
                [
                    InlineKeyboardButton(
                        text=t(lang, "common.main_menu"),
                        callback_data="mn:main",
                    )
                ],
            ]
        )
        text = (
            f"{t(lang, 'premium.title')}\n\n"
            f"{t(lang, 'payment.amount', amount=fmt_price(amount))}\n"
            f"{t(lang, 'payment.stars_line', amount=stars)}\n\n"
            f"{t(lang, 'payment.pending_hint')}"
        )
        if callback.message is not None:
            await callback.message.answer(text, reply_markup=keyboard)
        else:
            await bot.send_message(callback.from_user.id, text, reply_markup=keyboard)
        await callback.answer()
        return

    # ---------- Click / Payme ----------
    if provider == "click" and not settings.click_enabled:
        await callback.answer(t(lang, "payment.not_configured"), show_alert=True)
        return
    if provider == "payme" and not settings.payme_enabled:
        await callback.answer(t(lang, "payment.not_configured"), show_alert=True)
        return

    payment = await payments_q.create_payment(
        session,
        user_id=user.id,
        payment_type=payment_type,
        provider=PaymentProvider(provider),
        amount=amount,
        currency=settings.currency,
        period_days=days,
        movie_id=movie.id if movie else None,
        payload={"kind": kind},
    )

    url = (
        _click_url(payment.id, amount)
        if provider == "click"
        else _payme_url(payment.id, amount, lang)
    )
    if url is None:
        await callback.answer(t(lang, "payment.not_configured"), show_alert=True)
        return

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "payment.open_link"), url=url)],
            [
                InlineKeyboardButton(
                    text=t(lang, "common.main_menu"),
                    callback_data="mn:main",
                )
            ],
        ]
    )
    text = (
        f"{t(lang, 'premium.title')}\n\n"
        f"{t(lang, 'payment.amount', amount=fmt_price(amount))}\n\n"
        f"{t(lang, 'payment.pending_hint')}"
    )
    if callback.message is not None:
        await callback.message.answer(text, reply_markup=keyboard)
    else:
        await bot.send_message(callback.from_user.id, text, reply_markup=keyboard)
    await callback.answer()


# ------------------------------------------------------------------
#  Telegram Stars: pre-checkout va muvaffaqiyatli to'lov
# ------------------------------------------------------------------
@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery, lang) -> None:
    info = _parse_stars_payload(query.invoice_payload)
    if info is None:
        await query.answer(
            ok=False, error_message=t(lang, "errors.generic")[:200]
        )
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def stars_success(
    message: Message,
    session: AsyncSession,
    user: User,
    lang,
    bot,
) -> None:
    payment_info = message.successful_payment
    if payment_info is None:
        return

    info = _parse_stars_payload(payment_info.invoice_payload)
    if info is None or info["user_id"] != user.tg_id:
        logger.warning("Notanish Stars payload: %s", payment_info.invoice_payload)
        return

    charge_id = payment_info.telegram_payment_charge_id
    existing = await payments_q.get_by_external(
        session, PaymentProvider.STARS, charge_id
    )
    if existing is not None:
        return  # idempotent

    kind = info["kind"]
    movie_id = info["movie_id"] or None
    is_movie = kind == "movie"

    payment = await payments_q.create_payment(
        session,
        user_id=user.id,
        payment_type=PaymentType.SINGLE_MOVIE if is_movie else PaymentType.SUBSCRIPTION,
        provider=PaymentProvider.STARS,
        amount=payment_info.total_amount,
        currency=payment_info.currency,
        period_days=SUBSCRIPTION_DAYS.get(kind, 0),
        movie_id=movie_id,
        external_id=charge_id,
        payload=info,
    )
    await activate_payment(session, payment, bot)

