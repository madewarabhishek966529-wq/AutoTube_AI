"""SQLAlchemy models (doc 02_ARCHITECTURE.md)."""

import datetime as dt
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, ForeignKey, Boolean, UniqueConstraint, Index
)
from sqlalchemy.orm import relationship

from .db import Base


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


class SettingsRow(Base):
    __tablename__ = "settings"
    id = Column(Integer, primary_key=True, default=1)
    niche = Column(String, default="science and space explainers")
    language = Column(String, default="en")
    voice = Column(String, default="af_heart")
    timezone = Column(String, default="Asia/Kolkata")
    create_time = Column(String, default="16:30")
    publish_time = Column(String, default="19:00")
    review_mode = Column(Boolean, default=True)
    daily_enabled = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=now_utc, onupdate=now_utc)


class Topic(Base):
    __tablename__ = "topics"
    id = Column(Integer, primary_key=True)
    title = Column(String, nullable=False)
    title_hash = Column(String, nullable=False, index=True)
    source_name = Column(String, nullable=False)
    source_url = Column(Text, nullable=False)
    source_text = Column(Text, nullable=False)
    status = Column(String, default="candidate")  # candidate / used / rejected
    created_at = Column(DateTime, default=now_utc)

    __table_args__ = (Index("ix_topics_status_created", "status", "created_at"),)


class Script(Base):
    __tablename__ = "scripts"
    id = Column(Integer, primary_key=True)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=False)
    script_json = Column(Text, nullable=False)
    word_count = Column(Integer, nullable=False)
    similarity_max = Column(Integer, default=0)
    verifier_report = Column(Text, nullable=True)
    version = Column(Integer, default=1)
    created_at = Column(DateTime, default=now_utc)

    topic = relationship("Topic")


class Video(Base):
    __tablename__ = "videos"
    id = Column(Integer, primary_key=True)
    idempotency_key = Column(String, nullable=False, unique=True, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=True)
    script_id = Column(Integer, ForeignKey("scripts.id"), nullable=True)
    state = Column(String, nullable=False, index=True)  # see states doc
    file_path = Column(Text, nullable=True)
    duration = Column(Integer, nullable=True)
    title = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    tags = Column(Text, nullable=True)
    publish_at = Column(DateTime, nullable=True)
    youtube_video_id = Column(String, nullable=True, index=True)
    attempts = Column(Integer, default=0)
    next_retry_at = Column(DateTime, nullable=True, index=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=now_utc)

    topic = relationship("Topic")
    script = relationship("Script")


class Asset(Base):
    __tablename__ = "assets"
    id = Column(Integer, primary_key=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False)
    kind = Column(String, nullable=False)  # audio / image / clip / subtitle
    path = Column(Text, nullable=False)
    source_url = Column(Text, nullable=True)
    license = Column(String, nullable=True)
    provider = Column(String, nullable=True)

    video = relationship("Video")


class JobEvent(Base):
    __tablename__ = "job_events"
    id = Column(Integer, primary_key=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=True)
    stage = Column(String, nullable=False)
    level = Column(String, nullable=False)  # info / warn / error
    message = Column(Text, nullable=False)
    at = Column(DateTime, default=now_utc)

    video = relationship("Video")


class Analytics(Base):
    __tablename__ = "analytics"
    id = Column(Integer, primary_key=True)
    video_id = Column(Integer, ForeignKey("videos.id"), nullable=False)
    fetched_at = Column(DateTime, default=now_utc)
    views = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    comments = Column(Integer, default=0)

    video = relationship("Video")