"""
Saved learning-sheet export files for My library.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import UTC, datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from models.domain.auth import Base

LEARNING_SHEET_FORMAT_PDF = "pdf"
LEARNING_SHEET_FORMAT_DOCX = "docx"


def generate_learning_sheet_uuid() -> str:
    """Generate a UUID string for a saved learning-sheet file."""
    return str(uuid.uuid4())


class LibraryLearningSheet(Base):
    """User-owned PDF or DOCX exported from the canvas learning-sheet dialog."""

    __tablename__ = "library_learning_sheets"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_learning_sheet_uuid,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    diagram_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("diagrams.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(8), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    __table_args__ = (Index("ix_library_learning_sheets_user_updated", "user_id", "updated_at"),)

    def __repr__(self) -> str:
        return f"<LibraryLearningSheet {self.id}: {self.title}>"
