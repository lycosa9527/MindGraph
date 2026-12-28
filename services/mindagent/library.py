"""Private teacher preferences and explicitly published school teaching materials."""

from collections.abc import Sequence

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, and_, case, delete, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from models.domain.auth import User
from services.mindagent.library_search import EXCERPT_CHARS, Passage, rank_passages, search_terms
from services.mindagent.models import Memory, Source


class _LibraryInput(BaseModel):
    """Never accept client-provided membership, owner or record identifiers."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    subject: str = Field(default="", max_length=80, pattern=r"^[^\x00\r\n]*$")


class MemoryInput(_LibraryInput):
    """An explicit private preference; the empty subject applies everywhere."""

    content: str = Field(min_length=1, max_length=1000, pattern=r"^[^\x00]+$")


class SourceInput(_LibraryInput):
    """Ingestion is private by default, including for batch callers."""

    title: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00\r\n]+$")
    content: str = Field(min_length=1, max_length=50000, pattern=r"^[^\x00]+$")
    shared: bool = False


def _owned(model: type[Memory] | type[Source], user: User) -> ColumnElement[bool]:
    return and_(model.user_id == user.id, model.organization_id == user.organization_id)


def _visible(user: User) -> ColumnElement[bool]:
    if user.organization_id is None:
        return _owned(Source, user)
    return and_(
        Source.organization_id == user.organization_id,
        or_(Source.user_id == user.id, Source.shared.is_(True)),
    )


async def _lock_library(db: AsyncSession, user: User) -> None:
    """Serialize duplicate checks even when there is no existing record to lock."""
    if db.get_bind().dialect.name == "postgresql":
        key = func.hashtextextended(f"mindagent:library:{user.id}", 0)
        await db.execute(select(func.pg_advisory_xact_lock(key)))


async def list_memories(db: AsyncSession, user: User) -> Sequence[Memory]:
    """List the current membership's private preferences only."""
    stmt = select(Memory).where(_owned(Memory, user)).order_by(Memory.created_at.desc(), Memory.id)
    return (await db.scalars(stmt)).all()


async def remember(db: AsyncSession, user: User, entry: MemoryInput) -> Memory:
    """Return an identical existing preference on retry."""
    await _lock_library(db, user)
    stmt = (
        select(Memory)
        .where(_owned(Memory, user), Memory.subject == entry.subject, Memory.content == entry.content)
        .order_by(Memory.created_at, Memory.id)
        .limit(1)
    )
    memory = await db.scalar(stmt)
    if memory is None:
        memory = Memory(user_id=user.id, organization_id=user.organization_id, **entry.model_dump())
        db.add(memory)
        await db.flush()
    return memory


async def list_sources(db: AsyncSession, user: User) -> Sequence[Source]:
    """Only load the metadata displayed in the source picker."""
    stmt = (
        select(Source)
        .options(defer(Source.content, raiseload=True))
        .where(_visible(user))
        .order_by(Source.created_at.desc(), Source.id)
    )
    return (await db.scalars(stmt)).all()


async def ingest_sources(db: AsyncSession, user: User, entries: Sequence[SourceInput]) -> list[Source]:
    """Stage an ordered batch for one commit, without ever republishing a private row."""
    if user.organization_id is None and any(entry.shared for entry in entries):
        raise HTTPException(403, "School membership required to share materials")
    await _lock_library(db, user)
    results: list[Source] = []
    staged: dict[tuple[str, str, str, bool], Source] = {}
    for entry in entries:
        key = (entry.subject, entry.title, entry.content, entry.shared)
        if key not in staged:
            stmt = (
                select(Source)
                .where(_owned(Source, user))
                .filter_by(**entry.model_dump())
                .order_by(Source.created_at, Source.id)
                .limit(1)
            )
            source = await db.scalar(stmt)
            if source is None:
                source = Source(user_id=user.id, organization_id=user.organization_id, **entry.model_dump())
                db.add(source)
            staged[key] = source
        results.append(staged[key])
    await db.flush()
    return results


async def remove_entry(db: AsyncSession, user: User, model: type[Memory] | type[Source], entry_id: str) -> None:
    """Scope the mutation itself; published material is still owner-deletable only."""
    stmt = delete(model).where(_owned(model, user), model.id == entry_id).returning(model.id)
    if await db.scalar(stmt) is None:
        raise HTTPException(404, "Library entry not found")


async def recall(db: AsyncSession, user: User, subject: str) -> list[str]:
    """Give exact-subject preferences priority before limiting the private context."""
    stmt = (
        select(Memory.content)
        .where(_owned(Memory, user), Memory.subject.in_(("", subject)))
        .order_by((Memory.subject == subject).desc(), Memory.created_at.desc(), Memory.id)
        .limit(12)
    )
    return list(dict.fromkeys(await db.scalars(stmt)))


async def retrieve(db: AsyncSession, user: User, subject: str, query: str) -> list[Passage]:
    """Shortlist by keyword coverage in SQL, then rank precise, citable windows locally."""
    terms = search_terms(query)
    if not terms:
        return []
    # A title alone can identify a short note, but cannot locate evidence in a long document.
    short_note = func.length(Source.content) <= EXCERPT_CHARS
    matches = [
        or_(
            Source.content.icontains(term, autoescape=True),
            and_(short_note, Source.title.icontains(term, autoescape=True)),
        )
        for term in terms
    ]
    coverage = sum((case((match, 1), else_=0) for match in matches), start=literal(0))
    stmt = (
        select(Source.title, Source.content)
        .where(_visible(user), Source.subject.in_(("", subject)), or_(*matches))
        .order_by(coverage.desc(), (Source.user_id == user.id).desc(), Source.created_at.desc(), Source.id)
        .limit(32)
    )
    rows = await db.execute(stmt)
    return rank_passages(((title, content) for title, content in rows), terms, query)
