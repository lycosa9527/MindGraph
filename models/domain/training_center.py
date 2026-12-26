"""
Training center courses, chapters, and the watch clock.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Optional

from sqlalchemy import JSON, BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.domain.auth import Base

SETTINGS_ID = "default"
DEFAULT_CERTIFICATE_TITLE = "人工智能素养培训证书"
DEFAULT_CERTIFICATE_ISSUER = "北京思源智教科技有限公司"
DEFAULT_SERIAL_PREFIX = "MG-T"
DEFAULT_WATCH_PERCENT = 95
STATUS_DRAFT = "draft"
STATUS_PUBLISHED = "published"


def generate_training_center_uuid() -> str:
    """Generate a UUID string for training-center rows."""
    return str(uuid.uuid4())


class TrainingCenterSettings(Base):
    """One row: the certificate wording and how much of each lesson must be watched."""

    __tablename__ = "training_center_settings"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=SETTINGS_ID)
    certificate_title: Mapped[str] = mapped_column(String(80), nullable=False)
    issuer_name: Mapped[str] = mapped_column(String(80), nullable=False)
    template_id: Mapped[str] = mapped_column(String(16), nullable=False, default="classic", server_default="classic")
    serial_prefix: Mapped[str] = mapped_column(
        String(8), nullable=False, default=DEFAULT_SERIAL_PREFIX, server_default=DEFAULT_SERIAL_PREFIX
    )
    watch_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=DEFAULT_WATCH_PERCENT)


class TrainingCenterCourse(Base):
    """A published course is a list of lessons. Drafts stay off the teacher list."""

    __tablename__ = "training_center_courses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_training_center_uuid)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    cover_key: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    outline_overrides: Mapped[list[dict[str, str | int]] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=STATUS_DRAFT, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class TrainingCenterJob(Base):
    """Team upload and processing checkpoint. Only a release creates a learner lesson."""

    __tablename__ = "training_center_jobs"
    __table_args__ = (
        Index("ix_training_center_jobs_queue", "state", "updated_at"),
        Index("uq_training_center_jobs_request", "course_id", "author_id", "request_id", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_training_center_uuid)
    course_id: Mapped[str] = mapped_column(ForeignKey("training_center_courses.id"), index=True)
    author_id: Mapped[int] = mapped_column(Integer)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    sort_order: Mapped[int] = mapped_column(Integer)
    size: Mapped[int] = mapped_column(BigInteger)
    uploaded: Mapped[int] = mapped_column(BigInteger, default=0)
    upload_id: Mapped[str] = mapped_column(Text, default="")
    parts: Mapped[list[str]] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(20), default="uploading")
    error: Mapped[str] = mapped_column(String(40), default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    thumbnail_key: Mapped[str] = mapped_column(String(240), default="")
    caption_digest: Mapped[str] = mapped_column(String(64), default="")
    quiz_digest: Mapped[str] = mapped_column(String(64), default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )


class TrainingCenterLesson(Base):
    """One video. A shared lesson stores a COS key. A local upload stores a VOD row."""

    __tablename__ = "training_center_lessons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_training_center_uuid)
    course_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("training_center_courses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    vod_media_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("vod_media.id", ondelete="SET NULL"),
        nullable=True,
    )
    object_key: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=STATUS_DRAFT, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class TrainingCenterChapter(Base):
    """A dot on the play line. Seeking to it is allowed only after the teacher has reached it."""

    __tablename__ = "training_center_chapters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_training_center_uuid)
    lesson_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("training_center_lessons.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class TrainingCenterWatch(Base):
    """Credited time for one teacher and one lesson. The client does not get to declare it finished."""

    __tablename__ = "training_center_watches"

    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), primary_key=True)
    lesson_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("training_center_lessons.id", ondelete="CASCADE"),
        primary_key=True,
    )
    credited_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    watched_ranges: Mapped[list[list[int]] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    max_position_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_position_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_beat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    session_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
    last_activity_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_activity_session_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    quiz_attempt: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    quiz_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiz_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TrainingCenterActivity(Base):
    """A credited playback milestone, independent of later changes to the watch clock."""

    __tablename__ = "training_center_activities"
    __table_args__ = (
        CheckConstraint("kind IN ('started', 'resumed', 'completed')", name="ck_training_center_activities_kind"),
        Index("ix_training_center_activities_recent", "user_id", "occurred_at", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    lesson_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("training_center_lessons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    position_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    credited_ms: Mapped[int] = mapped_column(Integer, nullable=False)
