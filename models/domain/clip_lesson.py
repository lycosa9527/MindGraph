"""Clip teaching: one versioned recording, an ordered sequence, a deck and observations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.domain.auth import Base

PREVIEW_NONE = "none"
PREVIEW_PENDING = "pending"
PREVIEW_READY = "ready"
PREVIEW_FAILED = "failed"
PREVIEW_STATUSES = frozenset({PREVIEW_NONE, PREVIEW_PENDING, PREVIEW_READY, PREVIEW_FAILED})


def generate_clip_lesson_id() -> str:
    """Generate a UUID string for a lesson row."""
    return str(uuid.uuid4())


class ClipLesson(Base):
    """Organization lesson. The owner is the original creator, not an access grant."""

    __tablename__ = "clip_lessons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_clip_lesson_id)
    organization_id: Mapped[int] = mapped_column(Integer, ForeignKey("organizations.id"), nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    source_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # A title change advances revision but preserves the completion of the same cut.
    finished_revision: Mapped[int | None] = mapped_column(Integer)
    vod_media_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("vod_media.id", ondelete="SET NULL"),
        nullable=True,
    )
    local_video_key: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    trim_start_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    trim_end_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    deck_key: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    preview_pdf_key: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    preview_status: Mapped[str] = mapped_column(String(20), nullable=False, default=PREVIEW_NONE)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    chapters: Mapped[list["ClipLessonChapter"]] = relationship(
        back_populates="lesson",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ClipLessonChapter.start_ms",
    )
    comments: Mapped[list["ClipLessonComment"]] = relationship(
        back_populates="lesson",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("ix_clip_lessons_organization_id", "organization_id"),
        Index("ix_clip_lessons_owner_id", "owner_id"),
        Index("ix_clip_lessons_org_updated", "organization_id", "updated_at"),
    )


class ClipLessonAnalysis(Base):
    """System-owned job and sequence-time results. Only catalog recordings share a cache key."""

    __tablename__ = "clip_lesson_analyses"

    recording: Mapped[str] = mapped_column(String(256), primary_key=True)
    lesson_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("clip_lessons.id", ondelete="CASCADE"))
    # A shared cache entry outlives the lesson that dispatched its current worker.
    claim_lesson_id: Mapped[str | None] = mapped_column(String(36))
    claim_revision: Mapped[int | None] = mapped_column(Integer)
    source_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    job_id: Mapped[str] = mapped_column(String(36))
    lease_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    task_id: Mapped[str | None] = mapped_column(String(128))
    cues: Mapped[list[dict[str, int | str]]] = mapped_column(JSON)
    activities: Mapped[list[dict[str, int | str]]] = mapped_column(JSON)


class ClipLessonSlice(Base):
    """One independently addressable occurrence in playback order."""

    __tablename__ = "clip_lesson_slices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_clip_lesson_id)
    lesson_id: Mapped[str] = mapped_column(String(36), ForeignKey("clip_lessons.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    start_ms: Mapped[int] = mapped_column(Integer)
    end_ms: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (
        UniqueConstraint("lesson_id", "position", name="uq_clip_lesson_slices_position"),
        CheckConstraint("start_ms >= 0 AND (end_ms IS NULL OR end_ms > start_ms)", name="ck_clip_slice_range"),
    )


class ClipLessonChapter(Base):
    """A named point on the lesson timeline. The next chapter is the end."""

    __tablename__ = "clip_lesson_chapters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_clip_lesson_id)
    lesson_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("clip_lessons.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)

    lesson: Mapped[ClipLesson] = relationship(back_populates="chapters")

    __table_args__ = (
        UniqueConstraint("lesson_id", "start_ms", name="uq_clip_lesson_chapters_start"),
        Index("ix_clip_lesson_chapters_lesson_id", "lesson_id"),
    )


class ClipLessonComment(Base):
    """Organization comment. ``parent_id`` is set only for a reply to a root comment."""

    __tablename__ = "clip_lesson_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lesson_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("clip_lessons.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    parent_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("clip_lesson_comments.id", ondelete="CASCADE"),
        nullable=True,
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # Deliberately not a foreign key: removed occurrences keep their discussion history.
    slice_id: Mapped[str | None] = mapped_column(String(36))
    source_version: Mapped[int | None] = mapped_column(Integer)
    start_ms: Mapped[int | None] = mapped_column(Integer)
    end_ms: Mapped[int | None] = mapped_column(Integer)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    marks: Mapped[list[dict[str, str | float]]] = mapped_column(JSON, default=list, server_default="[]")
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    lesson: Mapped[ClipLesson] = relationship(back_populates="comments")

    __table_args__ = (
        Index("ix_clip_lesson_comments_lesson_id", "lesson_id"),
        Index("ix_clip_lesson_comments_user_id", "user_id"),
        Index("ix_clip_lesson_comments_parent_id", "parent_id"),
    )
