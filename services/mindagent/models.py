"""MindAgent storage. No provider conversation identifiers or raw model traces."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from models.domain.auth import Base


def new_id() -> str:
    """Return an opaque identifier independent of any model provider."""
    return uuid4().hex


def now() -> datetime:
    """Use timezone-aware timestamps for leases and timeline comparisons."""
    return datetime.now(UTC)


class Owned:
    """Private data is scoped by both the teacher and their membership."""

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    subject: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Thread(Owned, Base):
    """One teacher's conversation and revisioned diagram workspace."""

    __tablename__ = "mindagent_threads"
    __table_args__ = (Index("ix_ma_threads_owner", "user_id", "organization_id", "updated_at"),)

    title: Mapped[str] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    diagram: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict)
    active_run: Mapped[str | None] = mapped_column(String(32))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(Base):
    """Only committed teacher/assistant pairs enter future context."""

    __tablename__ = "mindagent_messages"
    __table_args__ = (Index("ix_ma_messages_thread", "thread_id", "position", unique=True),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    thread_id: Mapped[str] = mapped_column(ForeignKey("mindagent_threads.id", ondelete="CASCADE"))
    position: Mapped[int]
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text)


class Memory(Owned, Base):
    """A preference explicitly saved by its owner."""

    __tablename__ = "mindagent_memories"
    __table_args__ = (Index("ix_ma_memory_scope", "user_id", "organization_id", "subject"),)

    content: Mapped[str] = mapped_column(Text)


class Source(Owned, Base):
    """Teaching material, private until deliberately shared with the school."""

    __tablename__ = "mindagent_sources"
    __table_args__ = (Index("ix_ma_source_scope", "organization_id", "subject", "user_id"),)

    title: Mapped[str] = mapped_column(String(120))
    content: Mapped[str] = mapped_column(Text)
    shared: Mapped[bool] = mapped_column(default=False)


class Release(Base):
    """Append-only prompt bundle; the highest version is active."""

    __tablename__ = "mindagent_releases"

    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    templates: Mapped[dict[str, str]] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(String(300))
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Run(Base):
    """A bounded timeline of allowlisted operational metadata, never message content."""

    __tablename__ = "mindagent_runs"
    __table_args__ = (Index("ix_ma_runs_started", "started_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    status: Mapped[str] = mapped_column(String(16))
    version: Mapped[int]
    events: Mapped[list[dict]] = mapped_column(JSON)
