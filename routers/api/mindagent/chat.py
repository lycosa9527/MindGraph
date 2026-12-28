"""Single-user conversation endpoints for the native MindAgent runtime."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from models.domain.auth import User
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from services.mindagent.models import Message, Thread
from services.mindagent.runtime import TurnInput, prepare
from services.mindagent.storage import owned_thread, session_scope, threads_for
from utils.auth import get_current_user

router = APIRouter(prefix="/threads")
Principal = Annotated[User, Depends(get_current_user)]


class NewThread(BaseModel):
    """Client-provided display metadata, not an authorization scope."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00]+$")
    subject: str = Field(default="", max_length=80, pattern=r"^[^\x00\r\n]*$")


def _summary(thread: Thread) -> dict:
    return {
        "id": thread.id,
        "title": thread.title,
        "subject": thread.subject,
        "updated_at": thread.updated_at.isoformat(),
    }


@router.get("")
async def conversations(user: Principal) -> list[dict]:
    """List this teacher's conversations, newest activity first."""
    async with session_scope(user) as db:
        rows = await db.scalars(threads_for(user).order_by(Thread.updated_at.desc()))
        return [_summary(thread) for thread in rows]


@router.post("", status_code=201)
async def create_conversation(user: Principal, body: NewThread) -> dict:
    """Create a private workspace without contacting an upstream chat provider."""
    async with session_scope(user) as db:
        thread = Thread(
            user_id=user.id,
            organization_id=user.organization_id,
            title=" ".join(body.title.split()),
            subject=body.subject,
        )
        db.add(thread)
        await db.flush()
        summary = _summary(thread)
        await db.commit()
        return summary


@router.get("/{thread_id}/messages")
async def messages(thread_id: str, user: Principal) -> list[dict]:
    """Return only committed messages, never model or tool internals."""
    async with session_scope(user) as db:
        await owned_thread(db, user, thread_id)
        rows = await db.scalars(select(Message).where(Message.thread_id == thread_id).order_by(Message.position))
        return [{"id": row.id, "role": row.role, "content": row.content} for row in rows]


@router.delete("/{thread_id}", status_code=204)
async def remove_conversation(thread_id: str, user: Principal) -> Response:
    """Cascade private messages and diagram history, preserving explicit preferences."""
    async with session_scope(user) as db:
        thread = await owned_thread(db, user, thread_id, lock=True)
        await db.delete(thread)
        await db.commit()
    return Response(status_code=204)


@router.post("/{thread_id}/turns")
async def reply(thread_id: str, user: Principal, body: TurnInput, request: Request) -> StreamingResponse:
    """Run one bounded turn and stream only its public result."""
    await check_endpoint_rate_limit(
        "mindagent_chat", get_rate_limit_identifier(user, request), max_requests=12, window_seconds=60
    )
    turn = await prepare(user, thread_id, body)
    return StreamingResponse(
        turn.events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store", "X-Accel-Buffering": "no"},
    )
