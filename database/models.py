"""
SQLAlchemy ORM models — mirrors database/schema.sql exactly.
Using DeclarativeBase for SQLAlchemy 2.0 style.
Swap DB_PATH for a PostgreSQL URL in config/settings.py to migrate.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    Boolean, CheckConstraint, Column, Date, DateTime, Float,
    ForeignKey, Index, Integer, String, Text, UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Trend(Base):
    __tablename__ = "trends"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    slug            = Column(String, unique=True, nullable=False)
    display_name    = Column(String, nullable=False)
    category        = Column(String, nullable=False)
    gender_segment  = Column(String, nullable=False)
    first_seen_date = Column(Date, nullable=False)
    last_updated    = Column(DateTime, default=func.now(), onupdate=func.now())
    is_active       = Column(Boolean, default=True)

    scores          = relationship("TrendScore", back_populates="trend", cascade="all, delete-orphan")
    raw_data        = relationship("RawDataPoint", back_populates="trend")
    images          = relationship("Image", back_populates="trend")
    report_trends   = relationship("ReportTrend", back_populates="trend")

    def __repr__(self) -> str:
        return f"<Trend {self.slug} [{self.lifecycle_stage}]>"

    @property
    def latest_score(self) -> Optional[float]:
        if self.scores:
            return sorted(self.scores, key=lambda s: s.score_date, reverse=True)[0].raw_score
        return None

    @property
    def lifecycle_stage(self) -> str:
        if self.scores:
            return sorted(self.scores, key=lambda s: s.score_date, reverse=True)[0].lifecycle_stage
        return "Emerging"


class TrendScore(Base):
    __tablename__ = "trend_scores"
    __table_args__ = (UniqueConstraint("trend_id", "score_date"),)

    id               = Column(Integer, primary_key=True, autoincrement=True)
    trend_id         = Column(Integer, ForeignKey("trends.id", ondelete="CASCADE"), nullable=False)
    score_date       = Column(Date, nullable=False)
    raw_score        = Column(Float, default=0.0, nullable=False)
    frequency_score  = Column(Float, default=0.0)
    engagement_score = Column(Float, default=0.0)
    velocity_score   = Column(Float, default=0.0)
    authority_score  = Column(Float, default=0.0)
    lifecycle_stage  = Column(String, default="Emerging", nullable=False)
    mention_count    = Column(Integer, default=0)
    ai_description   = Column(Text)

    trend = relationship("Trend", back_populates="scores")


class RawDataPoint(Base):
    __tablename__ = "raw_data_points"

    id               = Column(Integer, primary_key=True, autoincrement=True)
    trend_id         = Column(Integer, ForeignKey("trends.id", ondelete="SET NULL"), nullable=True)
    source_name      = Column(String, nullable=False)
    source_url       = Column(Text)
    scraped_at       = Column(DateTime, default=func.now())
    raw_keyword      = Column(String, nullable=False)
    context_text     = Column(Text)
    engagement_value = Column(Integer, default=0)
    source_authority = Column(Float, default=0.5)

    trend = relationship("Trend", back_populates="raw_data")


class Image(Base):
    __tablename__ = "images"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    trend_id        = Column(Integer, ForeignKey("trends.id", ondelete="SET NULL"), nullable=True)
    source_url      = Column(Text, nullable=False)
    source_domain   = Column(String, default="unknown")
    local_path      = Column(Text, nullable=False)
    file_hash       = Column(String, unique=True, nullable=False)
    phash           = Column(String)
    width           = Column(Integer)
    height          = Column(Integer)
    dominant_colors = Column(Text)  # JSON
    image_type      = Column(String, default="unknown")
    is_real_photo   = Column(Boolean, default=True)
    cached_at       = Column(DateTime, default=func.now())
    last_used_date  = Column(Date)

    trend              = relationship("Trend", back_populates="images")
    selection_logs     = relationship("ImageSelectionLog", back_populates="image")


class ImageSelectionLog(Base):
    __tablename__ = "image_selection_log"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    report_id       = Column(Integer, ForeignKey("reports.id", ondelete="CASCADE"), nullable=True)
    trend_id        = Column(Integer, ForeignKey("trends.id", ondelete="CASCADE"), nullable=True)
    image_id        = Column(Integer, ForeignKey("images.id", ondelete="CASCADE"), nullable=True)
    res_score       = Column(Float, default=0.0)
    comp_score      = Column(Float, default=0.0)
    auth_score      = Column(Float, default=0.0)
    aesthetic_score = Column(Float, default=0.0)
    diversity_bonus = Column(Float, default=0.0)
    final_score     = Column(Float, default=0.0)
    selected        = Column(Boolean, default=False)
    grid_position   = Column(Integer)
    rejection_reason = Column(Text)
    logged_at       = Column(DateTime, default=func.now())

    image  = relationship("Image", back_populates="selection_logs")
    report = relationship("Report", back_populates="selection_logs")


class Report(Base):
    __tablename__ = "reports"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    issue_number = Column(Integer, nullable=False)
    report_date  = Column(Date, nullable=False)
    season_label = Column(String, nullable=False)
    pdf_path     = Column(Text)
    html_path    = Column(Text)
    trend_count  = Column(Integer, default=0)
    generated_at = Column(DateTime, default=func.now())
    sent_at      = Column(DateTime)

    report_trends   = relationship("ReportTrend", back_populates="report", cascade="all, delete-orphan")
    color_palettes  = relationship("ColorPalette", back_populates="report", cascade="all, delete-orphan")
    skin_colors     = relationship("SkinTypeColor", back_populates="report", cascade="all, delete-orphan")
    email_log       = relationship("EmailLog", back_populates="report")
    selection_logs  = relationship("ImageSelectionLog", back_populates="report")


class ReportTrend(Base):
    __tablename__ = "report_trends"
    __table_args__ = (UniqueConstraint("report_id", "trend_id"),)

    report_id        = Column(Integer, ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    trend_id         = Column(Integer, ForeignKey("trends.id", ondelete="CASCADE"), primary_key=True)
    section_order    = Column(Integer, nullable=False)
    score_at_publish = Column(Float)
    lifecycle_at_pub = Column(String)

    report = relationship("Report", back_populates="report_trends")
    trend  = relationship("Trend", back_populates="report_trends")


class ColorPalette(Base):
    __tablename__ = "color_palettes"

    id               = Column(Integer, primary_key=True, autoincrement=True)
    report_id        = Column(Integer, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False)
    hex_code         = Column(String, nullable=False)
    color_name       = Column(String)
    palette_category = Column(String, default="neutral")
    palette_rank     = Column(Integer, nullable=False)
    trend_ids        = Column(Text)  # JSON
    ai_pairing_note  = Column(Text)

    report = relationship("Report", back_populates="color_palettes")


class SkinTypeColor(Base):
    __tablename__ = "skin_type_colors"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    report_id       = Column(Integer, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False)
    skin_type       = Column(String, nullable=False)
    hex_code        = Column(String, nullable=False)
    color_name      = Column(String)
    trend_id        = Column(Integer, ForeignKey("trends.id"), nullable=True)
    affinity_score  = Column(Float)
    rank_in_type    = Column(Integer)
    ai_styling_line = Column(Text)

    report = relationship("Report", back_populates="skin_colors")


class Subscriber(Base):
    __tablename__ = "subscribers"

    id                 = Column(Integer, primary_key=True, autoincrement=True)
    email              = Column(String, unique=True, nullable=False)
    name               = Column(String)
    gender_pref        = Column(String, default="All")
    skin_type          = Column(String)
    subscribed_at      = Column(DateTime, default=func.now())
    unsubscribe_token  = Column(String, unique=True, nullable=False)
    is_active          = Column(Boolean, default=True)
    last_email_sent    = Column(DateTime)

    email_log = relationship("EmailLog", back_populates="subscriber")


class EmailLog(Base):
    __tablename__ = "email_log"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    subscriber_id = Column(Integer, ForeignKey("subscribers.id", ondelete="SET NULL"), nullable=True)
    report_id     = Column(Integer, ForeignKey("reports.id", ondelete="SET NULL"), nullable=True)
    email_type    = Column(String, nullable=False)
    sent_at       = Column(DateTime, default=func.now())
    status        = Column(String, default="sent")
    error_message = Column(Text)

    subscriber = relationship("Subscriber", back_populates="email_log")
    report     = relationship("Report", back_populates="email_log")


class Alert(Base):
    __tablename__ = "alerts"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    trend_id      = Column(Integer, ForeignKey("trends.id", ondelete="CASCADE"), nullable=True)
    alert_type    = Column(String, nullable=False)
    alert_message = Column(Text, nullable=False)
    triggered_at  = Column(DateTime, default=func.now())
    sent_at       = Column(DateTime)
    delta_value   = Column(Float)
