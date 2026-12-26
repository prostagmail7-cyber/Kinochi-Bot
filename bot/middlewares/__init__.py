"""Update middlewares."""

from bot.middlewares.db import DbSessionMiddleware
from bot.middlewares.errors import ErrorMiddleware
from bot.middlewares.subscription import SubscriptionMiddleware
from bot.middlewares.throttling import ThrottlingMiddleware
from bot.middlewares.user import UserMiddleware

__all__ = [
    "DbSessionMiddleware",
    "ErrorMiddleware",
    "SubscriptionMiddleware",
    "ThrottlingMiddleware",
    "UserMiddleware",
]
