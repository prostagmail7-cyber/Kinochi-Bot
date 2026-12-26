"""Premium ekrani, obuna va promo-kodlar."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import (
    Movie,
    PaymentStatus,
    PaymentType,
    PromoCode,
    User,
)
from bot.database.queries import movies as movies_q
from bot.database.queries import payments as payments_q
from bot.database.queries import promo as promo_q
from bot.database.queries import users as users_q
from bot.handlers.common import safe_edit
from bot.i18n import t
from bot.keyboards.callbacks import PremiumCB
from bot.keyboards.inline import (
    back_to_menu_kb,
    payment_methods_kb,
    premium_kb,
    promo_prompt_kb,
)
from bot.services.pricing import (
    SUBSCRIPTION_DAYS,
    available_providers,
    get_prices,
    is_premium_enabled,
)
from bot.states.payment import PromoState
from bot.utils.formatting import fmt_date, fmt_number, fmt_price
from bot.utils.menu_texts import common_texts, menu_texts

router = Router(name="premium")

_STATUS_KEYS = {
    PaymentStatus.PAID: "payment.status_paid",
    PaymentStatus.PENDING: "payment.status_pending",
    PaymentStatus.FAILED: "payment.status_failed",
    PaymentStatus.CANCELED: "payment.status_canceled",
    PaymentStatus.REFUNDED: "payment.status_refunded",
}


def _premium_text(lang, user: User | None, movie: Movie | None, prices) -> str:
    text = f"{t(lang, 'premium.title')}\n\n{t(lang, 'premium.text')}"
    text += (
        f"\n\n{t(lang, 'premium.subscription_1m', price=fmt_price(prices.price_1m))}"
        f"\n{t(lang, 'premium.subscription_3m', price=fmt_price(prices.price_3m))}"
    )
    if movie is not None:
        text += f"\n{t(lang, 'premium.movie_price', price=fmt_price(prices.movie_price))}"
    if user is not None and users_q.is_premium_active(user):
        text += "\n\n" + t(
            lang, "premium.active_until", date=fmt_date(user.premium_until)
        )
    return text


async def show_premium_screen(
    target: Message | CallbackQuery,
    session: AsyncSession,
    user: User,
    lang,
    movie: Movie | None = None,
) -> None:
    if not await is_premium_enabled(session):
        text = t(lang, "premium.disabled")
        if isinstance(target, CallbackQuery):
            await safe_edit(target, text, back_to_menu_kb(lang))
            await target.answer()
        else:
            await target.answer(text)
        return

    prices = await get_prices(session, movie)
    text = _premium_text(lang, user, movie, prices)
    keyboard = premium_kb(
        lang,
        price_1m=fmt_price(prices.price_1m),
        price_3m=fmt_price(prices.price_3m),
        movie=movie,
        movie_price=fmt_price(prices.movie_price),
    )
    if isinstance(target, CallbackQuery):
        await safe_edit(target, text, keyboard)
        await target.answer()
    else:
        await target.answer(text, reply_markup=keyboard)


@router.message(StateFilter(None), F.text.in_(menu_texts("premium")))
async def premium_button(
    message: Message, session: AsyncSession, user: User, lang
) -> None:
    await show_premium_screen(message, session, user, lang)


@router.callback_query(PremiumCB.filter(F.action.in_({"sub1m", "sub3m", "movie"})))
async def choose_plan(
    callback: CallbackQuery,
    callback_data: PremiumCB,
    session: AsyncSession,
    user: User,
    lang,
) -> None:
    movie: Movie | None = None
    if callback_data.action == "movie":
        movie = await movies_q.get_by_id(session, callback_data.movie_id)
        if movie is None:
            await callback.answer(t(lang, "movie.not_available"), show_alert=True)
            return

    prices = await get_prices(session, movie)
    if callback_data.action == "sub1m":
        amount, stars, kind = prices.price_1m, prices.stars_1m, "sub1m"
    elif callback_data.action == "sub3m":
        amount, stars, kind = prices.price_3m, prices.stars_3m, "sub3m"
    else:
        amount, stars, kind = prices.movie_price, prices.stars_movie, "movie"

    text = (
        f"{t(lang, 'premium.title')}\n\n"
        f"{t(lang, 'payment.amount', amount=fmt_price(amount))}\n"
        f"{t(lang, 'payment.stars_line', amount=stars)}\n\n"
        f"{t(lang, 'payment.choose_method')}"
    )
    keyboard = payment_methods_kb(
        lang,
        kind=kind,
        movie_id=movie.id if movie else 0,
        available=available_providers(),
    )
    await safe_edit(callback, text, keyboard)
    await callback.answer()


@router.callback_query(PremiumCB.filter(F.action == "promo"))
async def promo_start(
    callback: CallbackQuery,
    callback_data: PremiumCB,
    lang,
    state: FSMContext,
) -> None:
    await state.set_state(PromoState.enter_code)
    await state.update_data(promo_movie_id=callback_data.movie_id)
    await safe_edit(
        callback,
        t(lang, "payment.promo_prompt"),
        promo_prompt_kb(lang),
    )
    await callback.answer()


@router.callback_query(PremiumCB.filter(F.action == "my"))
async def my_payments(
    callback: CallbackQuery, session: AsyncSession, user: User, lang
) -> None:
    items = await payments_q.list_user_payments(session, user.id, limit=10)
    if not items:
        await safe_edit(callback, t(lang, "payment.no_payments"), back_to_menu_kb(lang))
        await callback.answer()
        return

    lines = [t(lang, "payment.my_payments"), "━━━━━━━━━━━━━━"]
    for payment in items:
        kind_key = (
            "payment.kind_subscription"
            if payment.payment_type == PaymentType.SUBSCRIPTION
            else "payment.kind_movie"
        )
        if payment.currency == "XTR":
            amount = f"{fmt_number(payment.amount)} ⭐"
        else:
            amount = fmt_price(payment.amount, payment.currency)
        status_key = _STATUS_KEYS.get(payment.status, "payment.status_pending")
        lines.append(
            f"#{payment.id} · {fmt_date(payment.created_at)}\n"
            f"{t(lang, kind_key)} — {amount}\n"
            f"{t(lang, status_key)}"
        )
        lines.append("───")

    await safe_edit(callback, "\n".join(lines), back_to_menu_kb(lang))
    await callback.answer()


@router.message(StateFilter(PromoState.enter_code), F.text)
async def promo_redeem(
    message: Message,
    session: AsyncSession,
    user: User,
    lang,
    state: FSMContext,
) -> None:
    text = (message.text or "").strip()
    if text in common_texts("cancel") or text in common_texts("main_menu"):
        await state.clear()
        await message.answer(t(lang, "start.menu_title"))
        return

    result, promo = await promo_q.redeem(session, user, text)
    await state.clear()

    if result == promo_q.PromoResult.OK and promo is not None:
        until = await users_q.grant_premium(session, user, promo.days)
        await message.answer(
            t(lang, "payment.promo_success", days=promo.days)
            + "\n"
            + t(lang, "premium.active_until", date=fmt_date(until))
        )
        return

    if result == promo_q.PromoResult.ALREADY_USED:
        await message.answer(t(lang, "payment.promo_used"))
    else:
        await message.answer(t(lang, "payment.promo_invalid"))
