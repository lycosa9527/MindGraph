"""Short transactions and explicit ownership barriers for MindAgent."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from services.mindagent.models import Message, Thread, now
from utils.db.rls_context import RlsContext, rls_async_session


@asynccontextmanager
async def session_scope(user: User) -> AsyncIterator[AsyncSession]:
    """Bind the authenticated principal, never a school or teacher from input."""
    async with rls_async_session(RlsContext.from_user(user)) as db:
        yield db


def threads_for(user: User):
    """Constrain even database roles with RLS bypass to the current membership."""
    return select(Thread).where(Thread.user_id == user.id, Thread.organization_id == user.organization_id)


async def owned_thread(db: AsyncSession, user: User, thread_id: str, *, lock: bool = False) -> Thread:
    """Return the private thread or the same response as a missing ID."""
    query = threads_for(user).where(Thread.id == thread_id)
    thread = await db.scalar(query.with_for_update() if lock else query)
    if thread is None:
        raise HTTPException(404, "Conversation not found")
    return thread


async def begin_turn(user: User, thread_id: str, run_id: str) -> tuple[Thread, list[Message]]:
    """Serialize turns without holding a pooled connection during generation."""
    async with session_scope(user) as db:
        thread = await owned_thread(db, user, thread_id, lock=True)
        if thread.active_run and thread.lease_until and thread.lease_until > now():
            raise HTTPException(409, "A reply is already in progress")
        thread.active_run = run_id
        thread.lease_until = now() + timedelta(minutes=4)
        query = select(Message).where(Message.thread_id == thread_id).order_by(Message.position.desc()).limit(16)
        history = list(reversed((await db.scalars(query)).all()))
        await db.flush()
        db.expunge_all()
        await db.commit()
        return thread, history


async def end_turn(
    user: User, snapshot: Thread, pair: tuple[str, str] | None, position: int, proposal: dict | None
) -> bool:
    """Only the active lease can append a complete pair or store a preview."""
    async with session_scope(user) as db:
        thread = await owned_thread(db, user, snapshot.id, lock=True)
        if thread.active_run != snapshot.active_run:
            return False
        thread.active_run = thread.lease_until = None
        stale = proposal is not None and thread.diagram != snapshot.diagram
        if pair and not stale:
            if proposal is not None:
                thread.diagram = proposal
            thread.updated_at = now()
            for index, role in enumerate(("user", "assistant")):
                db.add(Message(thread_id=thread.id, position=position + index, role=role, content=pair[index]))
        await db.commit()
        return not stale
