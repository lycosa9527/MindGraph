"""
Saved WorkBuddy HTML course sites for My library.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from models.domain.auth import Base


def generate_course_resource_uuid() -> str:
    """Generate a UUID string for a saved course resource."""
    return str(uuid.uuid4())


class LibraryCourseResource(Base):
    """User-owned WorkBuddy HTML site stored as unpacked files on COS or disk."""

    __tablename__ = "library_course_resources"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_course_resource_uuid,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    cos_prefix: Mapped[str] = mapped_column(String(255), nullable=False)
    share_token: Mapped[str] = mapped_column(String(48), nullable=False)
    share_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    share_max_viewers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    entry_path: Mapped[str] = mapped_column(String(255), nullable=False, default="index.html")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        Index("ix_library_course_resources_user_updated", "user_id", "updated_at"),
        Index("uq_library_course_resources_share_token", "share_token", unique=True),
    )

    def __repr__(self) -> str:
        return f"<LibraryCourseResource {self.id}: {self.title}>"


class LibraryCourseResourceViewer(Base):
    """One signed-in account that has opened a course share link."""

    __tablename__ = "library_course_resource_viewers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    resource_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("library_course_resources.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    first_viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        UniqueConstraint(
            "resource_id",
            "user_id",
            name="uq_library_course_resource_viewers_resource_user",
        ),
    )

    def __repr__(self) -> str:
        return f"<LibraryCourseResourceViewer {self.resource_id}:{self.user_id}>"
