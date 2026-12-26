"""Database modellari (SQLAlchemy 2.0, async).

Jadvallar:
    users, admins, movies, genres, movie_genres, episodes,
    channels, saved_movies, payments, promo_codes, promo_redemptions,
    search_history, view_logs, settings, audit_logs
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bot.database.base import Base, TimestampMixin


# ============================================================
#  ENUM lar
# ============================================================
class Language(str, enum.Enum):
    UZ = "uz"
    RU = "ru"


class MovieType(str, enum.Enum):
    MOVIE = "movie"
    SERIAL = "serial"
    ANIME = "anime"
    CARTOON = "cartoon"


class ChannelType(str, enum.Enum):
    FORCE = "force"   # majburiy obuna
    POST = "post"     # post kanali


class AdminRole(str, enum.Enum):
    OWNER = "owner"
    ADMIN = "admin"


class SavedType(str, enum.Enum):
    FAVORITE = "favorite"       # sevimlilar
    WATCH_LATER = "watch_later"  # keyinroq ko'raman


class PaymentProvider(str, enum.Enum):
    CLICK = "click"
    PAYME = "payme"
    STARS = "stars"
    MANUAL = "manual"


class PaymentStatus(str, enum.Enum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    CANCELED = "canceled"
    REFUNDED = "refunded"


class PaymentType(str, enum.Enum):
    SUBSCRIPTION = "subscription"     # premium obuna
    SINGLE_MOVIE = "single_movie"     # bitta kino


def _enum(enum_cls: type[enum.Enum], length: int = 16) -> SAEnum:
    """DB da enum ni matn ko'rinishida saqlaydigan ustun."""
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=lambda e: [m.value for m in e],
    )


# ============================================================
#  USERS
# ============================================================
class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language: Mapped[Language] = mapped_column(_enum(Language, 8), default=Language.UZ, nullable=False)
    language_selected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    is_premium: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    premium_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    last_active: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=True
    )

    saved: Mapped[list["SavedMovie"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User tg_id={self.tg_id} name={self.full_name!r}>"


# ============================================================
#  ADMINS
# ============================================================
class Admin(Base, TimestampMixin):
    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    role: Mapped[AdminRole] = mapped_column(_enum(AdminRole, 8), default=AdminRole.ADMIN)
    # Erkin huquqlar: {"movies": true, "broadcast": true, "channels": false, ...}
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)
    added_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    user: Mapped["User"] = relationship(lazy="selectin")

    def has_permission(self, key: str) -> bool:
        if self.role == AdminRole.OWNER:
            return True
        return bool(self.permissions.get(key, False))


# ============================================================
#  GENRES
# ============================================================
movie_genres = Table(
    "movie_genres",
    Base.metadata,
    Column("movie_id", ForeignKey("movies.id", ondelete="CASCADE"), primary_key=True),
    Column("genre_id", ForeignKey("genres.id", ondelete="CASCADE"), primary_key=True),
)


class Genre(Base, TimestampMixin):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name_uz: Mapped[str] = mapped_column(String(128), nullable=False)
    name_ru: Mapped[str] = mapped_column(String(128), nullable=False)

    movies: Mapped[list["Movie"]] = relationship(
        secondary=movie_genres, back_populates="genres", lazy="selectin"
    )

    def display_name(self, lang: Language) -> str:
        return self.name_ru if lang == Language.RU else self.name_uz


# ============================================================
#  MOVIES
# ============================================================
class Movie(Base, TimestampMixin):
    __tablename__ = "movies"
    __table_args__ = (
        Index("ix_movies_title", "title"),
        Index("ix_movies_year", "year"),
        Index("ix_movies_type_active", "movie_type", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Foydalanuvchi yuboradigan kod (masalan "123") — noyob
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)

    description_uz: Mapped[str] = mapped_column(Text, default="")
    description_ru: Mapped[str] = mapped_column(Text, default="")

    poster_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    video_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trailer_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    movie_type: Mapped[MovieType] = mapped_column(_enum(MovieType), default=MovieType.MOVIE)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    language: Mapped[str | None] = mapped_column(String(128), nullable=True)
    quality: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duration: Mapped[int | None] = mapped_column(Integer, nullable=True)  # daqiqa
    rating: Mapped[float] = mapped_column(Float, default=0.0)
    actors: Mapped[str | None] = mapped_column(Text, nullable=True)
    director: Mapped[str | None] = mapped_column(String(255), nullable=True)

    is_premium: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    price: Mapped[int] = mapped_column(Integer, default=0)  # 0 => default_movie_price
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    views: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    genres: Mapped[list["Genre"]] = relationship(
        secondary=movie_genres, back_populates="movies", lazy="selectin"
    )
    episodes: Mapped[list["Episode"]] = relationship(
        back_populates="movie",
        cascade="all, delete-orphan",
        order_by="Episode.season, Episode.episode_num",
        lazy="selectin",
    )

    @property
    def is_serial(self) -> bool:
        return self.movie_type in (MovieType.SERIAL, MovieType.ANIME)

    @property
    def description(self) -> str:
        return self.description_uz or self.description_ru

    def description_for(self, lang: Language) -> str:
        if lang == Language.RU:
            return self.description_ru or self.description_uz
        return self.description_uz or self.description_ru

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Movie code={self.code} title={self.title!r}>"


# ============================================================
#  EPISODES (serial qismlari)
# ============================================================
class Episode(Base, TimestampMixin):
    __tablename__ = "episodes"
    __table_args__ = (
        UniqueConstraint("movie_id", "season", "episode_num", name="uq_episode_unique"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    movie_id: Mapped[int] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    season: Mapped[int] = mapped_column(Integer, default=1)
    episode_num: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    video_file_id: Mapped[str] = mapped_column(String(255), nullable=False)

    is_premium: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    views: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    movie: Mapped["Movie"] = relationship(back_populates="episodes", lazy="selectin")

    @property
    def label(self) -> str:
        if self.season and self.season > 1:
            return f"S{self.season}E{self.episode_num}"
        return f"{self.episode_num}-qism"


# ============================================================
#  CHANNELS (majburiy obuna + post kanallar)
# ============================================================
class Channel(Base, TimestampMixin):
    __tablename__ = "channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), default="")
    invite_link: Mapped[str | None] = mapped_column(String(255), nullable=True)
    type: Mapped[ChannelType] = mapped_column(_enum(ChannelType, 8), default=ChannelType.FORCE)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    @property
    def is_force(self) -> bool:
        return self.type == ChannelType.FORCE

    @property
    def is_post(self) -> bool:
        return self.type == ChannelType.POST

    @property
    def url(self) -> str:
        if self.invite_link:
            return self.invite_link
        if str(self.chat_id).startswith("-100"):
            return f"https://t.me/c/{str(self.chat_id)[4:]}"
        return f"https://t.me/{self.chat_id}"


# ============================================================
#  SAVED MOVIES
# ============================================================
class SavedMovie(Base, TimestampMixin):
    __tablename__ = "saved_movies"
    __table_args__ = (
        UniqueConstraint("user_id", "movie_id", "type", name="uq_saved_unique"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    movie_id: Mapped[int] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    type: Mapped[SavedType] = mapped_column(_enum(SavedType, 16), default=SavedType.FAVORITE)

    user: Mapped["User"] = relationship(back_populates="saved", lazy="selectin")
    movie: Mapped["Movie"] = relationship(lazy="selectin")


# ============================================================
#  PAYMENTS
# ============================================================
class Payment(Base, TimestampMixin):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_status_provider", "status", "provider"),
        Index("ix_payments_external", "provider", "external_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    movie_id: Mapped[int | None] = mapped_column(
        ForeignKey("movies.id", ondelete="SET NULL"), nullable=True
    )

    payment_type: Mapped[PaymentType] = mapped_column(_enum(PaymentType), nullable=False)
    provider: Mapped[PaymentProvider] = mapped_column(_enum(PaymentProvider), nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        _enum(PaymentStatus), default=PaymentStatus.PENDING, nullable=False
    )

    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="UZS")
    period_days: Mapped[int] = mapped_column(Integer, default=0)

    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="payments", lazy="selectin")
    movie: Mapped["Movie"] = relationship(lazy="selectin")


# ============================================================
#  PROMO CODES
# ============================================================
class PromoCode(Base, TimestampMixin):
    __tablename__ = "promo_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    days: Mapped[int] = mapped_column(Integer, default=30)
    max_uses: Mapped[int] = mapped_column(Integer, default=0)  # 0 => cheksiz
    uses: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    redemptions: Mapped[list["PromoRedemption"]] = relationship(
        back_populates="promo", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def uses_left(self) -> int | None:
        if self.max_uses == 0:
            return None
        return max(self.max_uses - self.uses, 0)


class PromoRedemption(Base, TimestampMixin):
    __tablename__ = "promo_redemptions"
    __table_args__ = (
        UniqueConstraint("promo_id", "user_id", name="uq_promo_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    promo_id: Mapped[int] = mapped_column(
        ForeignKey("promo_codes.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    promo: Mapped["PromoCode"] = relationship(back_populates="redemptions", lazy="selectin")


# ============================================================
#  SEARCH HISTORY
# ============================================================
class SearchHistory(Base, TimestampMixin):
    __tablename__ = "search_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    query: Mapped[str] = mapped_column(String(255), nullable=False)


# ============================================================
#  VIEW LOGS
# ============================================================
class ViewLog(Base, TimestampMixin):
    __tablename__ = "view_logs"
    __table_args__ = (
        Index("ix_viewlogs_movie", "movie_id"),
        Index("ix_viewlogs_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    movie_id: Mapped[int | None] = mapped_column(
        ForeignKey("movies.id", ondelete="SET NULL"), nullable=True
    )
    episode_id: Mapped[int | None] = mapped_column(
        ForeignKey("episodes.id", ondelete="SET NULL"), nullable=True
    )


# ============================================================
#  SETTINGS (key-value)
# ============================================================
class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# ============================================================
#  AUDIT LOGS (admin harakatlari)
# ============================================================
class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admin_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
