"""Bot konfiguratsiyasi (pydantic-settings orqali .env dan o'qiladi)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Barcha sozlamalar yagona joyda."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---------- Bot ----------
    bot_token: str = Field(default="", description="Telegram bot token")
    owner_id: int = Field(default=0, description="Bot egasining Telegram ID")
    admin_ids: str = Field(default="", description="Vergul bilan ajratilgan admin ID lar")

    # ---------- Database ----------
    database_url: str = Field(default="sqlite+aiosqlite:///./data/movies.db")
    sql_echo: bool = Field(default=False)

    # ---------- Defaults ----------
    default_language: str = Field(default="uz")
    support_username: str = Field(default="@support")
    log_level: str = Field(default="INFO")

    # ---------- Webhook ----------
    use_webhook: bool = Field(default=False)
    webhook_host: str = Field(default="0.0.0.0")
    webhook_port: int = Field(default=8080)
    webhook_base_url: str = Field(default="")
    webhook_path: str = Field(default="/webhook")
    webhook_secret: str = Field(default="")

    # ---------- To'lov webhook serveri (Click / Payme) ----------
    payments_webhook_enabled: bool = Field(default=True)
    payments_webhook_host: str = Field(default="0.0.0.0")
    payments_webhook_port: int = Field(default=8080)
    payments_webhook_base_url: str = Field(default="")

    # ---------- Premium narxlar ----------
    price_1m: int = Field(default=15000)
    price_3m: int = Field(default=40000)
    default_movie_price: int = Field(default=5000)
    currency: str = Field(default="UZS")

    # ---------- To'lov provayderlari ----------
    stars_enabled: bool = Field(default=True)
    click_enabled: bool = Field(default=False)
    payme_enabled: bool = Field(default=False)

    click_service_id: str = Field(default="")
    click_merchant_id: str = Field(default="")
    click_merchant_user_id: str = Field(default="")
    click_secret_key: str = Field(default="")

    payme_merchant_id: str = Field(default="")
    payme_key: str = Field(default="")

    # ---------- Derived / helpers ----------
    @property
    def admin_id_set(self) -> set[int]:
        """Owner + admin ID lar to'plami."""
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
    def effective_payments_webhook_port(self) -> int:
        """Deploy platformalari beradigan ``PORT`` ni ustuvor qo'llaydi.

        Railway/Render kabi platformalar portni ``PORT`` env orqali beradi;
        u bo'lmasa ``PAYMENTS_WEBHOOK_PORT`` ishlatiladi.
        """
        raw = os.environ.get("PORT", "").strip()
        if raw.isdigit():
            return int(raw)
        return self.payments_webhook_port

    @property
    def database_path(self) -> Path | None:
        """SQLite fayl yo'li (agar SQLite bo'lsa)."""
        if not self.is_sqlite:
            return None
        raw = self.database_url.split("///", 1)[-1]
        return (BASE_DIR / raw).resolve() if not Path(raw).is_absolute() else Path(raw)

    def validate_runtime(self) -> None:
        """Ishga tushishdan oldingi majburiy tekshiruvlar."""
        if not self.bot_token or ":" not in self.bot_token:
            raise RuntimeError(
                "BOT_TOKEN topilmadi yoki noto'g'ri. .env faylini to'ldiring "
                "(.env.example dan nusxa oling)."
            )
        if not self.owner_id:
            raise RuntimeError("OWNER_ID ko'rsatilmagan. .env fayliga Telegram ID ingizni yozing.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings: Settings = get_settings()
