"""
Dedicated share links for one diagram.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from models.domain.auth import Base


class DiagramShareLink(Base):
    """One stable token that opens a diagram under the owner's link permission."""

    __tablename__ = "diagram_share_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    diagram_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("diagrams.id", ondelete="CASCADE"),
        nullable=False,
    )
    token: Mapped[str] = mapped_column(String(32), nullable=False)
    permission: Mapped[str] = mapped_column(String(20), nullable=False, default="specified")
    created_by_user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        UniqueConstraint("diagram_id", name="uq_diagram_share_links_diagram"),
        UniqueConstraint("token", name="uq_diagram_share_links_token"),
    )

    def __repr__(self) -> str:
        return f"<DiagramShareLink diagram={self.diagram_id} permission={self.permission}>"
