"""Authenticated MindAgent memory and teaching-material routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel

from models.domain.auth import User
from services.mindagent import library
from services.mindagent.models import Memory, Source
from services.mindagent.storage import session_scope
from utils.auth import get_current_user


router = APIRouter()
_Actor = Annotated[User, Depends(get_current_user)]
_EntryId = Annotated[str, Path(max_length=32, pattern=r"^[^\x00]+$")]


class MemoryView(BaseModel):
    """A teacher's private preference, without account fields."""

    id: str
    subject: str
    content: str


class SourceView(BaseModel):
    """Only metadata is returned, even when a material is shared."""

    id: str
    title: str
    subject: str
    shared: bool
    owned: bool

    @classmethod
    def for_user(cls, source: Source, user: User) -> "SourceView":
        """Compute ownership relative to the authenticated user."""
        return cls(
            id=source.id,
            title=source.title,
            subject=source.subject,
            shared=source.shared,
            owned=source.user_id == user.id,
        )


@router.get("/memories")
async def get_memories(user: _Actor) -> list[MemoryView]:
    """List all private memories across the teacher's subjects."""
    async with session_scope(user) as db:
        return [MemoryView.model_validate(row, from_attributes=True) for row in await library.list_memories(db, user)]


@router.post("/memories")
async def add_memory(body: library.MemoryInput, user: _Actor) -> MemoryView:
    """Save one private preference."""
    async with session_scope(user) as db:
        memory = await library.remember(db, user, body)
        result = MemoryView.model_validate(memory, from_attributes=True)
        await db.commit()
        return result


@router.delete("/memories/{entry_id}", status_code=204)
async def delete_memory(entry_id: _EntryId, user: _Actor) -> None:
    """Forget a private preference."""
    async with session_scope(user) as db:
        await library.remove_entry(db, user, Memory, entry_id)
        await db.commit()


@router.get("/sources")
async def get_sources(user: _Actor) -> list[SourceView]:
    """List owned and school-published teaching materials."""
    async with session_scope(user) as db:
        return [SourceView.for_user(row, user) for row in await library.list_sources(db, user)]


@router.post("/sources")
async def add_source(body: library.SourceInput, user: _Actor) -> SourceView:
    """Save one material, publishing only on an explicit request."""
    async with session_scope(user) as db:
        (source,) = await library.ingest_sources(db, user, [body])
        result = SourceView.for_user(source, user)
        await db.commit()
        return result


@router.delete("/sources/{entry_id}", status_code=204)
async def delete_source(entry_id: _EntryId, user: _Actor) -> None:
    """Remove an owned material, revoking any school publication."""
    async with session_scope(user) as db:
        await library.remove_entry(db, user, Source, entry_id)
        await db.commit()
