"""
Saved teaching-design Word files for My library.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import UTC, datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, Integer, LargeBinary, String, text
from sqlalchemy.orm import Mapped, mapped_column

from models.domain.auth import Base

TEACHING_DESIGN_FORMAT_DOCX = "docx"


def generate_teaching_design_uuid() -> str:
    """Generate a UUID string for a saved teaching-design file."""
    return str(uuid.uuid4())


class LibraryTeachingDesign(Base):
    """User-owned Word file archived from a MindMate teaching-design reply."""

    __tablename__ = "library_teaching_designs"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_teaching_design_uuid,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(8), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    conversation_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    message_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        Index("ix_library_teaching_designs_user_updated", "user_id", "updated_at"),
        Index(
            "uq_library_teaching_designs_user_message",
            "user_id",
            "message_id",
            unique=True,
            postgresql_where=text("message_id IS NOT NULL"),
        ),
    )

    def __repr__(self) -> str:
        return f"<LibraryTeachingDesign {self.id}: {self.title}>"
