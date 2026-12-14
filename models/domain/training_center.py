"""
Training center courses, chapters, and the watch clock.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.domain.auth import Base

SETTINGS_ID = "default"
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
    watch_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=90)


class TrainingCenterCourse(Base):
    """A published course is a list of lessons. Drafts stay off the teacher list."""

    __tablename__ = "training_center_courses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_training_center_uuid)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=STATUS_DRAFT, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class TrainingCenterLesson(Base):
    """One video. ``vod_media_id`` points at the Tencent catalog row, not the FileId."""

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
    max_position_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_position_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_beat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    session_id: Mapped[str] = mapped_column(String(36), nullable=False, default="")
