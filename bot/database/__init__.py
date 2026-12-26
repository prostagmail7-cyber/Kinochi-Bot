"""Database package: models, engine and focused query modules."""

from bot.database.engine import SessionLocal, dispose_engine, init_db, session_scope
from bot.database.models import (
    Admin,
    BotVerification,
    BroadcastLog,
    Episode,
    Genre,
    Movie,
    PostChannel,
    SavedMovie,
    Setting,
    SponsorChannel,
    User,
    WatchHistory,
)

__all__ = [
    "Admin",
    "BotVerification",
    "BroadcastLog",
    "Episode",
    "Genre",
    "Movie",
    "PostChannel",
    "SavedMovie",
    "SessionLocal",
    "Setting",
    "SponsorChannel",
    "User",
    "WatchHistory",
    "dispose_engine",
    "init_db",
    "session_scope",
]
