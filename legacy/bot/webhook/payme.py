"""Payme Merchant API (JSON-RPC 2.0).

Hujjat: https://developer.help.paycom.uz/metody-merchant-api/
Summalar tiyinda (so'm * 100). Avtorizatsiya: Basic Paycom:PAYME_KEY.
"""

from __future__ import annotations

import base64
import hmac
import logging
from datetime import datetime, timedelta, timezone

from aiohttp import web
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.engine import SessionLocal
from bot.database.models import (
    Payment,
    PaymentProvider,
    PaymentStatus,
    PaymentType,
)
from bot.database.queries import payments as payments_q
from bot.database.queries import users as users_q
from bot.services.activation import activate_payment

logger = logging.getLogger(__name__)

# Payme xato kodlari
ERR_AUTH = -32504
ERR_METHOD = -32601
ERR_PARAMS = -32602
ERR_INTERNAL = -32400
ERR_AMOUNT = -31001
ERR_TRANSACTION_NOT_FOUND = -31003
ERR_TRANSACTION_STATE = -31008
ERR_ORDER_NOT_FOUND = -31050
ERR_ORDER_BUSY = -31051


class PaymeError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _unauthorized() -> web.Response:
    return web.json_response(
        {
            "jsonrpc": "2.0",
            "id": None,
            "error": {
                "code": ERR_AUTH,
                "message": "Authorization failed",
            },
        }
    )


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def _to_ms(value: datetime | None) -> int:
    if value is None:
        return 0
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return int(value.timestamp() * 1000)


def _from_ms(value: int) -> datetime:
    """Payme vaqti (ms) -> naive UTC datetime (SQLite uchun)."""
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc).replace(tzinfo=None)


def _account_id(params: dict) -> int:
    account = params.get("account") or {}
    raw = account.get("order_id")
    try:
        return int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise PaymeError(ERR_ORDER_NOT_FOUND, "Order not found") from None


def _check_amount(payment: Payment, params: dict) -> None:
    try:
        amount = int(params.get("amount", 0))
    except (TypeError, ValueError):
        raise PaymeError(ERR_AMOUNT, "Incorrect amount") from None
    if amount != payment.amount * 100:
        raise PaymeError(ERR_AMOUNT, "Incorrect amount")


async def _get_payment(session: AsyncSession, order_id: int) -> Payment:
    payment = await payments_q.get_by_id(session, order_id)
    if payment is None or payment.provider != PaymentProvider.PAYME:
        raise PaymeError(ERR_ORDER_NOT_FOUND, "Order not found")
    return payment


def _payload(payment: Payment) -> dict:
    return payment.payload or {}


def _state(payment: Payment) -> int:
    if payment.status == PaymentStatus.PAID:
        return 2
    if payment.status == PaymentStatus.REFUNDED:
        return -2
    if payment.status in (PaymentStatus.CANCELED, PaymentStatus.FAILED):
        return -1
    return 1


def _times(payment: Payment) -> tuple[int, int, int, int]:
    payload = _payload(payment)
    return (
        int(payload.get("create_time", _to_ms(payment.created_at))),
        int(payload.get("perform_time", 0)),
        int(payload.get("cancel_time", 0)),
        int(payload.get("reason", 0)),
    )


def _transaction_result(payment: Payment) -> dict:
    create_time, perform_time, cancel_time, reason = _times(payment)
    return {
        "create_time": create_time,
        "perform_time": perform_time,
        "cancel_time": cancel_time,
        "transaction": str(payment.id),
        "state": _state(payment),
        "reason": reason,
    }


# ------------------------------------------------------------------
#  Merchant API metodlari
# ------------------------------------------------------------------
async def check_perform_transaction(session: AsyncSession, params: dict) -> dict:
    payment = await _get_payment(session, _account_id(params))
    _check_amount(payment, params)
    if payment.status != PaymentStatus.PENDING:
        raise PaymeError(ERR_TRANSACTION_STATE, "Transaction already performed")
    return {"allow": True}


async def create_transaction(session: AsyncSession, params: dict) -> dict:
    trans_id = str(params.get("id") or "")
    if not trans_id:
        raise PaymeError(ERR_PARAMS, "Transaction id is required")

    try:
        create_time = int(params.get("time", 0))
    except (TypeError, ValueError):
        create_time = 0

    payment = await _get_payment(session, _account_id(params))
    _check_amount(payment, params)

    # Idempotentlik: shu Payme tranzaksiyasi allaqachon bog'langan
    if payment.external_id == trans_id:
        _create, _perform, _cancel, _reason = _times(payment)
        return {
            "create_time": _create,
            "transaction": str(payment.id),
            "state": _state(payment),
        }

    if payment.status != PaymentStatus.PENDING:
        raise PaymeError(ERR_TRANSACTION_STATE, "Transaction already performed")
    if payment.external_id and payment.external_id != trans_id:
        raise PaymeError(ERR_ORDER_BUSY, "Another transaction is in progress")

    payment.external_id = trans_id
    payment.payload = {
        **(payment.payload or {}),
        "create_time": create_time or _now_ms(),
    }
    await session.commit()

    return {
        "create_time": create_time or _now_ms(),
        "transaction": str(payment.id),
        "state": 1,
    }


async def perform_transaction(session: AsyncSession, params: dict) -> dict:
    trans_id = str(params.get("id") or "")
    payment = (
        await session.execute(
            select(Payment).where(
                Payment.provider == PaymentProvider.PAYME,
                Payment.external_id == trans_id,
            )
        )
    ).scalar_one_or_none()
    if payment is None:
        raise PaymeError(ERR_TRANSACTION_NOT_FOUND, "Transaction not found")

    if payment.status == PaymentStatus.PAID:
        create_time, perform_time, cancel_time, reason = _times(payment)
        return {
            "perform_time": perform_time,
            "transaction": str(payment.id),
            "state": 2,
        }
    if payment.status != PaymentStatus.PENDING:
        raise PaymeError(ERR_TRANSACTION_STATE, "Transaction is cancelled")

    payment.payload = {
        **(payment.payload or {}),
        "perform_time": _now_ms(),
    }
    bot = params.pop("_bot", None)
    await activate_payment(session, payment, bot)

    create_time, perform_time, cancel_time, reason = _times(payment)
    return {
        "perform_time": perform_time,
        "transaction": str(payment.id),
        "state": 2,
    }


async def cancel_transaction(session: AsyncSession, params: dict) -> dict:
    trans_id = str(params.get("id") or "")
    payment = (
        await session.execute(
            select(Payment).where(
                Payment.provider == PaymentProvider.PAYME,
                Payment.external_id == trans_id,
            )
        )
    ).scalar_one_or_none()
    if payment is None:
        raise PaymeError(ERR_TRANSACTION_NOT_FOUND, "Transaction not found")

    try:
        reason = int(params.get("reason", 0))
    except (TypeError, ValueError):
        reason = 0

    if payment.status in (PaymentStatus.CANCELED, PaymentStatus.REFUNDED):
        create_time, perform_time, cancel_time, payload_reason = _times(payment)
        return {
            "cancel_time": cancel_time,
            "transaction": str(payment.id),
            "state": _state(payment),
        }

    was_paid = payment.status == PaymentStatus.PAID
    create_time, perform_time, _cancel, _reason = _times(payment)
    cancel_time = _now_ms()

    if was_paid:
        await payments_q.mark_refunded(session, payment)
        if payment.payment_type == PaymentType.SUBSCRIPTION:
            user = await users_q.get_by_id(session, payment.user_id)
            if user is not None:
                await users_q.revoke_premium(session, user)
    else:
        await payments_q.mark_canceled(session, payment)

    payment.payload = {
        **(payment.payload or {}),
        "cancel_time": cancel_time,
        "reason": reason,
    }
    await session.commit()

    return {
        "cancel_time": cancel_time,
        "transaction": str(payment.id),
        "state": -2 if was_paid else -1,
    }


async def check_transaction(session: AsyncSession, params: dict) -> dict:
    trans_id = str(params.get("id") or "")
    payment = (
        await session.execute(
            select(Payment).where(
                Payment.provider == PaymentProvider.PAYME,
                Payment.external_id == trans_id,
            )
        )
    ).scalar_one_or_none()
    if payment is None:
        raise PaymeError(ERR_TRANSACTION_NOT_FOUND, "Transaction not found")
    return _transaction_result(payment)


async def get_statement(session: AsyncSession, params: dict) -> dict:
    try:
        start = _from_ms(int(params.get("from", 0)))
        end = _from_ms(int(params.get("to", 0))) + timedelta(days=1)
    except (TypeError, ValueError):
        raise PaymeError(ERR_PARAMS, "Incorrect period") from None

    payments = (
        await session.execute(
            select(Payment).where(
                Payment.provider == PaymentProvider.PAYME,
                Payment.created_at >= start,
                Payment.created_at <= end,
                Payment.external_id.is_not(None),
            )
        )
    ).scalars().all()

    transactions = []
    for payment in payments:
        create_time, perform_time, cancel_time, reason = _times(payment)
        transactions.append(
            {
                "id": payment.external_id,
                "time": _to_ms(payment.created_at),
                "amount": payment.amount * 100,
                "account": {"order_id": str(payment.id)},
                "create_time": create_time,
                "perform_time": perform_time,
                "cancel_time": cancel_time,
                "transaction": str(payment.id),
                "state": _state(payment),
                "reason": reason,
            }
        )

    return {"transactions": transactions}


METHODS = {
    "CheckPerformTransaction": check_perform_transaction,
    "CreateTransaction": create_transaction,
    "PerformTransaction": perform_transaction,
    "CancelTransaction": cancel_transaction,
    "CheckTransaction": check_transaction,
    "GetStatement": get_statement,
}


def _authorized(request: web.Request) -> bool:
    if not settings.payme_key:
        logger.error("PAYME_KEY sozlanmagan")
        return False
    header = request.headers.get("Authorization", "")
    if not header.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(header[6:]).decode("utf-8")
    except Exception:
        return False
    login, sep, key = decoded.partition(":")
    if not sep or login != "Paycom":
        return False
    return hmac.compare_digest(key, settings.payme_key)


async def handle(request: web.Request) -> web.Response:
    if not _authorized(request):
        return _unauthorized()

    try:
        payload = await request.json()
    except Exception:
        payload = {}

    request_id = payload.get("id")
    method = payload.get("method", "")
    params = payload.get("params") or {}

    handler = METHODS.get(method)
    if handler is None:
        return web.json_response(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": ERR_METHOD, "message": "Method not found"},
            },
            status=200,
        )

    bot = request.app["bot"]
    try:
        async with SessionLocal() as session:
            if method == "PerformTransaction":
                # premium berilgach foydalanuvchiga xabar yuborish uchun
                params["_bot"] = bot
            result = await handler(session, params)
    except PaymeError as exc:
        return web.json_response(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": exc.code, "message": exc.message},
            },
            status=200,
        )
    except Exception:
        logger.exception("Payme webhook xatoligi: method=%s", method)
        return web.json_response(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": ERR_INTERNAL, "message": "Internal error"},
            },
            status=200,
        )

    return web.json_response({"jsonrpc": "2.0", "id": request_id, "result": result})
