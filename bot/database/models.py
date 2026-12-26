"""SQLAlchemy 2.0 models used by the movie bot."""

from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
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
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from bot.database.base import Base, TimestampMixin, utcnow


def _enum(enum_cls: type[enum.Enum], length: int = 16) -> SAEnum:
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=lambda values: [item.value for item in values],
    )


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class MovieKind(str, enum.Enum):
    MOVIE = "movie"
    SERIES = "series"


class SponsorKind(str, enum.Enum):
    CHANNEL = "channel"
    GROUP = "group"
    BOT = "bot"


movie_genres = Table(
    "movie_genres",
    Base.metadata,
    Column("movie_id", ForeignKey("movies.id", ondelete="CASCADE"), primary_key=True),
    Column("genre_id", ForeignKey("genres.id", ondelete="CASCADE"), primary_key=True),
)


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram user id
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    ui_mode: Mapped[str] = mapped_column(String(8), default="inline", nullable=False)
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    premium_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    saved: Mapped[list["SavedMovie"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )
    history: Mapped[list["WatchHistory"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="raise"
    )

    @property
    def premium_active(self) -> bool:
        if not self.is_premium:
            return False
        until = _aware(self.premium_until)
        return until is None or until > utcnow()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User {self.id} {self.full_name!r}>"


class Admin(Base, TimestampMixin):
    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    added_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Genre(Base, TimestampMixin):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)

    movies: Mapped[list["Movie"]] = relationship(
        secondary=movie_genres, back_populates="genres", lazy="raise"
    )


class Movie(Base, TimestampMixin):
    __tablename__ = "movies"
    __table_args__ = (
        Index("ix_movies_title", "title"),
        Index("ix_movies_year", "year"),
        Index("ix_movies_country", "country"),
        Index("ix_movies_kind_active", "kind", "is_active"),
    )

    # The auto-incrementing primary key doubles as the public numeric Code.
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    rating: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    kind: Mapped[MovieKind] = mapped_column(
        _enum(MovieKind, 8), default=MovieKind.MOVIE, nullable=False
    )

    poster_file_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    trailer_file_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_480: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_720: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_1080: Mapped[str | None] = mapped_column(String(512), nullable=True)

    is_vip: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    views: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    genres: Mapped[list[Genre]] = relationship(
        secondary=movie_genres, back_populates="movies", lazy="selectin"
    )
    episodes: Mapped[list["Episode"]] = relationship(
        back_populates="movie",
        cascade="all, delete-orphan",
        order_by="Episode.season, Episode.episode_number",
        lazy="selectin",
    )

    @property
    def is_series(self) -> bool:
        return self.kind == MovieKind.SERIES

    @property
    def available_qualities(self) -> list[str]:
        qualities: list[str] = []
        if self.file_480:
            qualities.append("480p")
        if self.file_720:
            qualities.append("720p")
        if self.file_1080:
            qualities.append("1080p")
        return qualities

    @property
    def genre_names(self) -> str:
        return ", ".join(genre.name for genre in self.genres)

    @property
    def seasons(self) -> list[int]:
        return sorted({episode.season for episode in self.episodes})

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Movie #{self.id} {self.title!r}>"


class Episode(Base, TimestampMixin):
    __tablename__ = "episodes"
    __table_args__ = (
        UniqueConstraint("movie_id", "season", "episode_number", name="uq_episode_unique"),
        Index("ix_episodes_movie_season", "movie_id", "season"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    movie_id: Mapped[int] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    season: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    episode_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_480: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_720: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_1080: Mapped[str | None] = mapped_column(String(512), nullable=True)
    views: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    movie: Mapped[Movie] = relationship(back_populates="episodes", lazy="raise")

    @property
    def label(self) -> str:
        return f"S{self.season:02d}E{self.episode_number:02d}"

    @property
    def available_qualities(self) -> list[str]:
        qualities: list[str] = []
        if self.file_480:
            qualities.append("480p")
        if self.file_720:
            qualities.append("720p")
        if self.file_1080:
            qualities.append("1080p")
        return qualities

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Episode {self.label} of movie={self.movie_id}>"


class SavedMovie(Base, TimestampMixin):
    __tablename__ = "saved_movies"
    __table_args__ = (UniqueConstraint("user_id", "movie_id", name="uq_saved_movie"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    movie_id: Mapped[int] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), index=True, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="saved", lazy="raise")
    movie: Mapped[Movie] = relationship(lazy="raise")


class WatchHistory(Base, TimestampMixin):
    __tablename__ = "watch_history"
    __table_args__ = (UniqueConstraint("user_id", "movie_id", name="uq_history_movie"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    movie_id: Mapped[int] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    episode_id: Mapped[int | None] = mapped_column(
        ForeignKey("episodes.id", ondelete="SET NULL"), nullable=True
    )
    season: Mapped[int | None] = mapped_column(Integer, nullable=True)
    episode_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quality: Mapped[str | None] = mapped_column(String(8), nullable=True)
    watched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="history", lazy="raise")
    movie: Mapped[Movie] = relationship(lazy="raise")
    episode: Mapped[Episode | None] = relationship(lazy="raise")


class SponsorChannel(Base, TimestampMixin):
    __tablename__ = "sponsor_channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), default="")
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invite_link: Mapped[str | None] = mapped_column(String(512), nullable=True)
    kind: Mapped[SponsorKind] = mapped_column(
        _enum(SponsorKind, 8), default=SponsorKind.CHANNEL, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_members: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_members: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_secret: Mapped[str | None] = mapped_column(String(128), nullable=True)
    added_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    @property
    def url(self) -> str:
        if self.invite_link:
            return self.invite_link
        if self.username:
            return f"https://t.me/{self.username}"
        if str(self.chat_id).startswith("-100"):
            return f"https://t.me/c/{str(self.chat_id)[4:]}"
        return "https://t.me/"

    @property
    def is_expired(self) -> bool:
        expires = _aware(self.expires_at)
        return expires is not None and expires <= utcnow()


class PostChannel(Base, TimestampMixin):
    __tablename__ = "post_channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), default="")
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    added_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class BotVerification(Base, TimestampMixin):
    __tablename__ = "bot_verifications"
    __table_args__ = (UniqueConstraint("sponsor_id", "user_id", name="uq_bot_verification"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sponsor_id: Mapped[int] = mapped_column(
        ForeignKey("sponsor_channels.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    sponsor: Mapped[SponsorChannel] = relationship(lazy="raise")


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)


class BroadcastLog(Base, TimestampMixin):
    __tablename__ = "broadcast_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    blocked: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="running", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
