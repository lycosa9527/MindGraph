"""
Saved MindMate conversation excerpts for My library.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from models.domain.auth import Base


def generate_conversation_clip_uuid() -> str:
    """Generate a UUID string for a saved conversation excerpt."""
    return str(uuid.uuid4())


class LibraryConversationClip(Base):
    """User-owned excerpt of selected MindMate private-chat turns."""

    __tablename__ = "library_conversation_clips"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=generate_conversation_clip_uuid,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    __table_args__ = (Index("ix_library_conversation_clips_user_updated", "user_id", "updated_at"),)

    def __repr__(self) -> str:
        return f"<LibraryConversationClip {self.id}: {self.title}>"
