"""CRUD queries — markaziy ma'lumotlar qatlami."""

from bot.database.queries import (
    admins,
    audit,
    channels,
    episodes,
    genres,
    history,
    movies,
    payments,
    promo,
    saved,
    settings as settings_q,
    stats,
    users,
)

__all__ = [
    "admins",
    "audit",
    "channels",
    "episodes",
    "genres",
    "history",
    "movies",
    "payments",
    "promo",
    "saved",
    "settings_q",
    "stats",
    "users",
]
