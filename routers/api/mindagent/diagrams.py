"""Authenticated review of one conversation's private mind map."""

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from models.domain.auth import User
from services.mindagent import diagrams
from services.mindagent.storage import owned_thread, session_scope
from utils.auth import get_current_user

router = APIRouter(prefix="/threads/{thread_id}/diagram")
Principal = Annotated[User, Depends(get_current_user)]


class Revision(BaseModel):
    """Require the version actually shown in the review."""

    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=0)


class Proposal(Revision):
    """Only the preview endpoint accepts new edits."""

    operations: list[dict] = Field(min_length=1, max_length=diagrams.MAX_NODES)


async def _edit(thread_id: str, user: User, change: Callable[[dict], dict]) -> dict:
    async with session_scope(user) as db:
        thread = await owned_thread(db, user, thread_id, lock=True)
        try:
            updated = change(thread.diagram)
        except diagrams.DiagramConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        thread.diagram = updated
        await db.commit()
        return diagrams.review(updated)


@router.get("")
async def get_diagram(thread_id: str, user: Principal, response: Response) -> dict:
    """Fetch the confirmed map, pending diff and prior revision summaries."""
    response.headers["Cache-Control"] = "private, no-store"
    async with session_scope(user) as db:
        thread = await owned_thread(db, user, thread_id)
        return diagrams.review(thread.diagram)


@router.post("/proposals")
async def preview(thread_id: str, body: Proposal, user: Principal) -> dict:
    """Validate manual edits using the same rules as model proposals."""
    return await _edit(thread_id, user, lambda state: diagrams.stage(state, body.revision, body.operations))


@router.post("/proposals/{proposal_id}/{decision}")
async def resolve(
    thread_id: str, proposal_id: str, decision: Literal["confirm", "reject"], body: Revision, user: Principal
) -> dict:
    """Apply or discard only the previously reviewed proposal."""
    return await _edit(
        thread_id,
        user,
        lambda state: diagrams.decide(state, body.revision, proposal_id, confirm=decision == "confirm"),
    )


@router.post("/undo")
async def undo(thread_id: str, body: Revision, user: Principal) -> dict:
    """Undo the latest confirmed edit, if not in review."""
    return await _edit(thread_id, user, lambda state: diagrams.undo(state, body.revision))


@router.get("/export")
async def export(thread_id: str, user: Principal, response: Response, revision: Annotated[int, Query(ge=0)]) -> dict:
    """Return a native spec without sharing the thread or creating a library item."""
    response.headers["Cache-Control"] = "private, no-store"
    async with session_scope(user) as db:
        thread = await owned_thread(db, user, thread_id)
        try:
            return diagrams.native_spec(thread.diagram, revision)
        except diagrams.DiagramConflict as exc:
            raise HTTPException(409, str(exc)) from exc
