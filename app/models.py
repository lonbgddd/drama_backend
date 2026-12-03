"""ORM models. sql/schema.sql is the hand-written, production DDL (extra CHECKs, trigram index);
keep both in sync."""
from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer,
    Numeric, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .core.db import Base

BigPK = BigInteger().with_variant(Integer, "sqlite")


def ts(**kw):
    return mapped_column(DateTime(timezone=True), server_default=func.now(), **kw)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(String(128), unique=True)
    platform: Mapped[str] = mapped_column(String(16))
    device_model: Mapped[str | None] = mapped_column(String(128))
    app_version: Mapped[str | None] = mapped_column(String(32))
    nickname: Mapped[str] = mapped_column(String(32))
    avatar_url: Mapped[str | None] = mapped_column(String(512))
    gender: Mapped[str | None] = mapped_column(String(8))
    bio: Mapped[str | None] = mapped_column(String(200))
    points_balance: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    total_earned: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    total_spent: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    vip_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = ts()
    last_login_at: Mapped[datetime] = ts()
    __table_args__ = (CheckConstraint("points_balance >= 0", name="ck_users_balance_nonneg"),)


class PointTransaction(Base):
    __tablename__ = "point_transactions"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    amount: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(24))
    reference_id: Mapped[str | None] = mapped_column(String(64))
    description: Mapped[str | None] = mapped_column(String(255))
    balance_after: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = ts()
    __table_args__ = (Index("ix_point_tx_user_created", "user_id", "created_at", "id"),)


class CheckinReward(Base):
    __tablename__ = "checkin_rewards"
    day: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    points: Mapped[int] = mapped_column(Integer)


class Checkin(Base):
    __tablename__ = "checkins"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    checkin_date: Mapped[date] = mapped_column(Date)  # local date, UTC+7
    streak_day: Mapped[int] = mapped_column(Integer)  # 1..7
    points: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = ts()
    __table_args__ = (UniqueConstraint("user_id", "checkin_date", name="uq_checkin_user_date"),)


class AdReward(Base):
    __tablename__ = "ad_rewards"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    ad_network: Mapped[str] = mapped_column(String(32))
    ad_unit_id: Mapped[str] = mapped_column(String(128))
    transaction_id: Mapped[str] = mapped_column(String(128))
    points: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = ts()
    __table_args__ = (
        UniqueConstraint("ad_network", "transaction_id", name="uq_ad_network_txn"),
        Index("ix_ad_rewards_user_created", "user_id", "created_at"),
    )


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64))
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64))
    slug: Mapped[str] = mapped_column(String(64), unique=True)


class Drama(Base):
    __tablename__ = "dramas"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(220), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    cover_vertical_url: Mapped[str | None] = mapped_column(String(512))
    cover_horizontal_url: Mapped[str | None] = mapped_column(String(512))
    release_year: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="ONGOING", server_default="ONGOING")
    total_episodes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    views_count: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    likes_count: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    rating: Mapped[float] = mapped_column(Numeric(3, 1), default=0, server_default="0")
    is_hot: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    is_recommended: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    banner_rank: Mapped[int | None] = mapped_column(Integer)  # not null => shown in the slider
    created_at: Mapped[datetime] = ts()
    __table_args__ = (
        Index("ix_dramas_views", "views_count"),
        Index("ix_dramas_created", "created_at"),
        Index("ix_dramas_status", "status"),
    )


class DramaCategory(Base):
    __tablename__ = "drama_categories"
    drama_id: Mapped[int] = mapped_column(ForeignKey("dramas.id", ondelete="CASCADE"), primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True)
    __table_args__ = (Index("ix_drama_categories_cat", "category_id", "drama_id"),)


class DramaTag(Base):
    __tablename__ = "drama_tags"
    drama_id: Mapped[int] = mapped_column(ForeignKey("dramas.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)
    __table_args__ = (Index("ix_drama_tags_tag", "tag_id", "drama_id"),)


class DramaPerson(Base):
    __tablename__ = "drama_people"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    drama_id: Mapped[int] = mapped_column(ForeignKey("dramas.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16))  # ACTOR | DIRECTOR
    __table_args__ = (Index("ix_drama_people_drama", "drama_id"),)


class Episode(Base):
    __tablename__ = "episodes"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    drama_id: Mapped[int] = mapped_column(ForeignKey("dramas.id", ondelete="CASCADE"))
    episode_number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str | None] = mapped_column(String(200))
    video_url: Mapped[str] = mapped_column(String(1024))
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    thumbnail_url: Mapped[str | None] = mapped_column(String(512))
    is_free: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"))
    unlock_points: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    views_count: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    __table_args__ = (UniqueConstraint("drama_id", "episode_number", name="uq_episode_drama_number"),)


class UserUnlockedEpisode(Base):
    __tablename__ = "user_unlocked_episodes"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    drama_id: Mapped[int] = mapped_column(ForeignKey("dramas.id", ondelete="CASCADE"))
    points_spent: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = ts()
    __table_args__ = (
        UniqueConstraint("user_id", "episode_id", name="uq_unlock_user_episode"),
        Index("ix_unlock_user_drama", "user_id", "drama_id"),
    )


class Favorite(Base):
    __tablename__ = "favorites"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    drama_id: Mapped[int] = mapped_column(ForeignKey("dramas.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = ts()
    __table_args__ = (Index("ix_favorites_user_created", "user_id", "created_at"),)


class WatchHistory(Base):
    __tablename__ = "watch_histories"
    id: Mapped[int] = mapped_column(BigPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    drama_id: Mapped[int] = mapped_column(ForeignKey("dramas.id", ondelete="CASCADE"))
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    watched_seconds: Mapped[int] = mapped_column(Integer, default=0)
    total_seconds: Mapped[int] = mapped_column(Integer, default=0)
    view_counted_episode_id: Mapped[int | None] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("user_id", "drama_id", name="uq_history_user_drama"),
        Index("ix_history_user_updated", "user_id", "updated_at"),
    )
