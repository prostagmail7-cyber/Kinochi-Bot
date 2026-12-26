"""Click SHOP-API webhook (Prepare / Complete).

Hujjat: https://docs.click.uz/click-api/
Imzo:  md5(click_trans_id + service_id + SECRET_KEY + merchant_trans_id
          + [merchant_prepare_id] + amount + action + sign_time)
"""

from __future__ import annotations

import hashlib
import logging
from decimal import Decimal, InvalidOperation

from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.engine import SessionLocal
from bot.database.models import PaymentProvider, PaymentStatus
from bot.database.queries import payments as payments_q
from bot.database.queries.users import utcnow
from bot.services.activation import activate_payment

logger = logging.getLogger(__name__)

# Click xato kodlari
OK = 0
ERR_SIGN = -1
ERR_PARAM = -2
ERR_ACTION = -3
ERR_ALREADY_PAID = -4
ERR_USER_NOT_FOUND = -5
ERR_TRANSACTION_NOT_FOUND = -6
ERR_UPDATE_FAILED = -7
ERR_CLICK_ERROR = -8
ERR_CANCELLED = -9

_ERROR_NOTES = {
    OK: "Success",
    ERR_SIGN: "SIGN CHECK FAILED!",
    ERR_PARAM: "Incorrect parameter amount",
    ERR_ACTION: "Action not found",
    ERR_ALREADY_PAID: "Already paid",
    ERR_USER_NOT_FOUND: "User does not exist",
    ERR_TRANSACTION_NOT_FOUND: "Transaction does not exist",
    ERR_UPDATE_FAILED: "Failed to update user",
    ERR_CLICK_ERROR: "Error in request from click",
    ERR_CANCELLED: "Transaction cancelled",
}


def _sign(*parts: str) -> str:
    return hashlib.md5("".join(parts).encode("utf-8")).hexdigest()


def _expected_sign(data: dict[str, str], secret: str) -> str:
    action = data.get("action", "")
    parts = [
        data.get("click_trans_id", ""),
        data.get("service_id", ""),
        secret,
        data.get("merchant_trans_id", ""),
    ]
    if action == "1":
        parts.append(data.get("merchant_prepare_id", ""))
    parts.extend([data.get("amount", ""), action, data.get("sign_time", "")])
    return _sign(*parts)


def _amounts_match(raw: str, expected: int) -> bool:
    try:
        return Decimal(raw) == Decimal(expected)
    except (InvalidOperation, TypeError):
        return False


def _response(data: dict[str, str], error: int, *, include_prepare: bool = False) -> web.Response:
    body: dict[str, object] = {
        "click_trans_id": data.get("click_trans_id", ""),
        "merchant_trans_id": data.get("merchant_trans_id", ""),
        "error": error,
        "error_note": _ERROR_NOTES.get(error, "Error"),
    }
    if include_prepare:
        body["merchant_prepare_id"] = data.get("merchant_trans_id", "")
    return web.json_response(body)


async def _read_form(request: web.Request) -> dict[str, str]:
    try:
        form = await request.post()
    except Exception:
        return {}
    return {key: str(value) for key, value in form.items()}


def _validate(data: dict[str, str]) -> int:
    required = ("click_trans_id", "service_id", "merchant_trans_id", "amount", "action", "sign_time", "sign_string")
    if any(not data.get(key) for key in required):
        return ERR_PARAM
    if settings.click_service_id and data["service_id"] != str(settings.click_service_id):
        return ERR_SIGN
    if not settings.click_secret_key:
        logger.error("CLICK_SECRET_KEY sozlanmagan")
        return ERR_SIGN
    expected = _expected_sign(data, settings.click_secret_key)
    if expected.lower() != data["sign_string"].lower():
        logger.warning("Click imzo mos kelmadi: %s != %s", expected, data["sign_string"])
        return ERR_SIGN
    return OK


async def handle_prepare(request: web.Request) -> web.Response:
    data = await _read_form(request)
    error = _validate(data)
    if error != OK:
        return _response(data, error)

    if data.get("action") != "0":
        return _response(data, ERR_ACTION)

    try:
        payment_id = int(data["merchant_trans_id"])
    except (TypeError, ValueError):
        return _response(data, ERR_TRANSACTION_NOT_FOUND)

    async with SessionLocal() as session:
        payment = await payments_q.get_by_id(session, payment_id)
        if payment is None or payment.provider != PaymentProvider.CLICK:
            return _response(data, ERR_TRANSACTION_NOT_FOUND)

        if payment.status == PaymentStatus.PAID:
            return _response(data, ERR_ALREADY_PAID)
        if payment.status != PaymentStatus.PENDING:
            return _response(data, ERR_CANCELLED)

        if not _amounts_match(data["amount"], payment.amount):
            return _response(data, ERR_PARAM)

        payment.payload = {
            **(payment.payload or {}),
            "click_trans_id": data["click_trans_id"],
            "click_paydoc_id": data.get("click_paydoc_id", ""),
            "click_prepare_time": utcnow().isoformat(),
        }
        await session.commit()

    logger.info("Click prepare: payment=%s", payment_id)
    return _response(data, OK, include_prepare=True)


async def handle_complete(request: web.Request) -> web.Response:
    data = await _read_form(request)
    error = _validate(data)
    if error != OK:
        return _response(data, error)

    if data.get("action") != "1":
        return _response(data, ERR_ACTION)

    try:
        payment_id = int(data["merchant_trans_id"])
    except (TypeError, ValueError):
        return _response(data, ERR_TRANSACTION_NOT_FOUND)

    # merchant_prepare_id bizning payment id bo'lishi shart
    prepare_id = data.get("merchant_prepare_id")
    if prepare_id and prepare_id != str(payment_id):
        return _response(data, ERR_TRANSACTION_NOT_FOUND)

    async with SessionLocal() as session:
        payment = await payments_q.get_by_id(session, payment_id)
        if payment is None or payment.provider != PaymentProvider.CLICK:
            return _response(data, ERR_TRANSACTION_NOT_FOUND)

        if payment.status == PaymentStatus.PAID:
            return _response(data, ERR_ALREADY_PAID)

        if not _amounts_match(data["amount"], payment.amount):
            return _response(data, ERR_PARAM)

        click_error = data.get("error", "0")
        try:
            click_error_code = int(click_error)
        except ValueError:
            click_error_code = 0

        if click_error_code < 0:
            await payments_q.mark_canceled(session, payment)
            await session.commit()
            logger.info("Click bekor qildi: payment=%s error=%s", payment_id, click_error)
            return _response(data, OK)

        payment.payload = {
            **(payment.payload or {}),
            "click_trans_id": data["click_trans_id"],
            "click_paydoc_id": data.get("click_paydoc_id", ""),
            "click_complete_time": utcnow().isoformat(),
        }
        bot = request.app["bot"]
        activated, _ = await activate_payment(session, payment, bot)
        if not activated:
            return _response(data, ERR_ALREADY_PAID)

    logger.info("Click to'lov tasdiqlandi: payment=%s", payment_id)
    return _response(data, OK)
