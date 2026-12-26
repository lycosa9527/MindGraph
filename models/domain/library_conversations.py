"""
MindMate conversations kept in My library.

Conversations themselves stay in Dify. Membership lives here, the same way
pinned conversations are tracked locally.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.domain.auth import Base

if TYPE_CHECKING:
    from models.domain.auth import User


class LibraryConversation(Base):
    """One MindMate conversation the user chose to keep in My library."""

    __tablename__ = "library_conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    saved_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    user: Mapped["User"] = relationship("User", lazy="selectin")

    __table_args__ = (
        UniqueConstraint("user_id", "conversation_id", name="uq_library_conversations_user_conv"),
        Index("ix_library_conversations_user_saved", "user_id", "saved_at"),
    )


class LibraryConversationBackfill(Base):
    """Marks that existing chats were copied into library membership once."""

    __tablename__ = "library_conversation_backfills"

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    backfilled_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
