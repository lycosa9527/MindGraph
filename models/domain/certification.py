"""
Teacher certification: a question bank, a frozen paper per attempt, a public number.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects import postgresql as pg
from sqlalchemy.orm import Mapped, mapped_column

from models.domain.auth import Base


def generate_cert_uuid() -> str:
    """Generate a UUID string for certification rows."""
    return str(uuid.uuid4())


class CertQuestion(Base):
    """One bank item. The correct choice never leaves the server on a candidate read."""

    __tablename__ = "cert_questions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_cert_uuid)
    topic: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    family_key: Mapped[str] = mapped_column(String(40), nullable=False)
    stem: Mapped[dict] = mapped_column(pg.JSONB, nullable=False)
    choices: Mapped[list] = mapped_column(pg.JSONB, nullable=False)
    correct_choice_id: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class CertExam(Base):
    """Blueprint. Slots name a topic and how many items to draw, not a fixed question list."""

    __tablename__ = "cert_exams"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_cert_uuid)
    title: Mapped[dict] = mapped_column(pg.JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="published", index=True)
    pass_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=80)
    time_limit_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=1200)
    slots: Mapped[list] = mapped_column(pg.JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class CertAttempt(Base):
    """One sitting for one person. The paper is stored once and is not redrawn on refresh."""

    __tablename__ = "cert_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_cert_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("cert_exams.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open", index=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    score_percent: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    passed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    pass_percent: Mapped[int] = mapped_column(Integer, nullable=False)
    paper: Mapped[list] = mapped_column(pg.JSONB, nullable=False)
    answers: Mapped[dict] = mapped_column(pg.JSONB, nullable=False, default=dict)
    cursor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index(
            "uq_cert_attempt_open",
            "user_id",
            "exam_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
    )


class CertCertificate(Base):
    """A public credential. The number stays resolvable after it is revoked."""

    __tablename__ = "cert_certificates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_cert_uuid)
    public_number: Mapped[str] = mapped_column(String(24), nullable=False, unique=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("cert_exams.id"), nullable=False)
    attempt_id: Mapped[str] = mapped_column(String(36), ForeignKey("cert_attempts.id"), nullable=False, unique=True)
    holder_name: Mapped[str] = mapped_column(String(100), nullable=False)
    certificate_title: Mapped[str | None] = mapped_column(String(80))
    issuer_name: Mapped[str | None] = mapped_column(String(80))
    template_id: Mapped[str | None] = mapped_column(String(16))
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
