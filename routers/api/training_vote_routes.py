"""Live class: a follower picks left or right, and the slide's counts update."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from models.domain.auth import User
from services.features.training.constants import ACTIVE_STATES
from services.features.training.courses.interact import clean_vote
from services.features.training.session_store import get_session
from services.features.training.sse import publish_event
from services.features.training.vote_store import cast_vote, read_vote_tally
from utils.auth import get_current_user

router = APIRouter()


class VoteBody(BaseModel):
    """The side this person is choosing."""

    choice: Literal["left", "right"]


async def _live_session(org_id: int) -> dict[str, Any]:
    session = await get_session(org_id)
    if session is None or session.get("state") not in ACTIVE_STATES:
        raise HTTPException(status_code=409, detail="no_live_session")
    return session


def _is_instructor(session: dict[str, Any], user: User) -> bool:
    instructor_id = session.get("instructor_id")
    return instructor_id is not None and int(instructor_id) == int(user.id)


def _vote_index(session: dict[str, Any]) -> int:
    raw_step = session.get("step")
    step = raw_step if isinstance(raw_step, dict) else {}
    if clean_vote(step.get("vote")) is None:
        raise HTTPException(status_code=400, detail="no_vote")
    return int(session.get("step_index") or 0)


@router.post("/vote")
async def post_vote(
    body: VoteBody,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """A follower picks a side. A later pick replaces the earlier one."""
    org_id = getattr(current_user, "organization_id", None)
    if org_id is None:
        raise HTTPException(status_code=403, detail="org_required")
    session = await _live_session(int(org_id))
    if _is_instructor(session, current_user):
        raise HTTPException(status_code=403, detail="instructor_watches")
    index = _vote_index(session)
    try:
        counts = await cast_vote(
            int(org_id),
            str(session.get("session_id") or ""),
            index,
            int(current_user.id),
            body.choice,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="unavailable") from exc
    await publish_event(
        int(org_id),
        "vote",
        {"step_index": index, "left": counts["left"], "right": counts["right"]},
    )
    return {"step_index": index, "left": counts["left"], "right": counts["right"], "mine": body.choice}


@router.get("/vote")
async def get_vote(
    org_id: int = Query(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Counts on the slide that is playing. Followers also learn their own side."""
    session = await _live_session(org_id)
    member = getattr(current_user, "organization_id", None)
    in_class = member is not None and int(member) == int(org_id)
    if not in_class and not _is_instructor(session, current_user):
        raise HTTPException(status_code=403, detail="class_only")
    index = _vote_index(session)
    tally = await read_vote_tally(
        org_id,
        str(session.get("session_id") or ""),
        index,
        int(current_user.id),
    )
    return {"step_index": index, **tally}
