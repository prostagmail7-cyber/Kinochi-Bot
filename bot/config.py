"""Application configuration loaded from environment variables / .env."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Telegram
    bot_token: str = Field(default="")
    owner_id: int = Field(default=0)
    admin_ids: str = Field(default="")

    # Database
    database_url: str = Field(default="sqlite+aiosqlite:///./data/moviebot.db")
    sql_echo: bool = Field(default=False)

    # Media storage
    # A private channel where every uploaded video/photo is copied. Telegram
    # returns file_ids for that private channel; sending by file_id is instant
    # and does not consume server bandwidth.
    db_channel_id: int = Field(default=0)

    # Defaults / UX
    support_username: str = Field(default="")
    default_ui: str = Field(default="inline")
    vip_price: str = Field(default="Batafsil ma’lumot uchun adminga murojaat qiling")
    vip_contact: str = Field(default="")

    # Web server
    web_host: str = Field(default="0.0.0.0")
    web_port: int = Field(default=8080)

    # Subscription checks
    sponsor_check_interval: int = Field(default=600, ge=60)
    subscription_cache_ttl: int = Field(default=300, ge=30)

    # Broadcasts
    broadcast_rate: int = Field(default=30, ge=1, le=30)
    broadcast_workers: int = Field(default=12, ge=1, le=30)

    # Optional shared secret used by partner bots to verify their subscribers
    # through POST /sponsor/verify.
    sponsor_verify_secret: str = Field(default="")

    # Logging
    log_level: str = Field(default="INFO")

    @property
    def admin_id_set(self) -> set[int]:
        ids: set[int] = set()
        for chunk in self.admin_ids.replace(" ", "").split(","):
            if chunk.isdigit():
                ids.add(int(chunk))
        if self.owner_id:
            ids.add(self.owner_id)
        return ids

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def sqlalchemy_url(self) -> str:
        """Normalize provider URLs (Render/Heroku) for SQLAlchemy asyncpg."""
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://") :]
        elif url.startswith("postgresql+psycopg://"):
            url = "postgresql+asyncpg://" + url[len("postgresql+psycopg://") :]
        if url.startswith("postgresql+asyncpg://") and "?" in url:
            # asyncpg rejects libpq options such as sslmode/channel_binding (Neon adds them).
            from urllib.parse import parse_qsl, urlencode
            base, query = url.split("?", 1)
            params = dict(parse_qsl(query))
            sslmode = params.pop("sslmode", None)
            params.pop("channel_binding", None)
            if sslmode and "ssl" not in params:
                params["ssl"] = sslmode
            url = base + ("?" + urlencode(params) if params else "")
        return url

    @property
    def database_path(self) -> Path | None:
        if not self.is_sqlite:
            return None
        raw = self.database_url.split("///", 1)[-1]
        path = Path(raw)
        return path if path.is_absolute() else (BASE_DIR / path).resolve()

    @property
    def effective_web_port(self) -> int:
        raw = os.environ.get("PORT", "").strip()
        return int(raw) if raw.isdigit() else self.web_port

    @property
    def log_dir(self) -> Path:
        return BASE_DIR / "logs"

    @property
    def log_file(self) -> Path:
        return self.log_dir / "bot.log"

    @property
    def contact(self) -> str:
        return self.vip_contact or self.support_username

    def validate_runtime(self) -> None:
        if not self.bot_token or ":" not in self.bot_token:
            raise RuntimeError(
                "BOT_TOKEN is missing or invalid. Copy .env.example to .env and "
                "set the token received from @BotFather."
            )
        if not self.owner_id:
            raise RuntimeError("OWNER_ID is required and must be your Telegram user ID.")
        if self.default_ui not in {"inline", "reply"}:
            raise RuntimeError("DEFAULT_UI must be either 'inline' or 'reply'.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
