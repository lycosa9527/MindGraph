"""Live class: a student saves a canvas, the slide lists who did."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from models.domain.auth import User
from services.features.training.constants import ACTIVE_STATES
from services.features.training.courses.diagram_spec import clean_diagram_spec
from services.features.training.courses.interact import clean_interact_diagram
from services.features.training.interact_diagram_store import (
    list_interact_diagrams,
    read_interact_diagram,
    save_interact_diagram,
)
from services.features.training.session_store import get_session
from utils.auth import get_current_user

router = APIRouter()


class InteractDiagramBody(BaseModel):
    """The canvas the student is handing in."""

    spec: dict[str, Any] = Field(default_factory=dict)
    step_index: int | None = Field(default=None, ge=0)


def _display_name(user: User) -> str:
    return str(getattr(user, "name", None) or f"User {user.id}")


async def _live_session(org_id: int) -> dict[str, Any]:
    session = await get_session(org_id)
    if session is None or session.get("state") not in ACTIVE_STATES:
        raise HTTPException(status_code=409, detail="no_live_session")
    return session


def _is_instructor(session: dict[str, Any], user: User) -> bool:
    instructor_id = session.get("instructor_id")
    return instructor_id is not None and int(instructor_id) == int(user.id)


def _step_ready(session: dict[str, Any]) -> dict[str, Any]:
    raw_step = session.get("step")
    step = raw_step if isinstance(raw_step, dict) else {}
    if clean_interact_diagram(step.get("interact_diagram")) is None:
        raise HTTPException(status_code=400, detail="no_interact_diagram")
    return step


@router.post("/interact-diagram")
async def post_interact_diagram(
    body: InteractDiagramBody,
    current_user: User = Depends(get_current_user),
) -> dict[str, bool]:
    """A follower saves the canvas they just edited, then returns to the slide."""
    org_id = getattr(current_user, "organization_id", None)
    if org_id is None:
        raise HTTPException(status_code=403, detail="org_required")
    session = await _live_session(int(org_id))
    if _is_instructor(session, current_user):
        raise HTTPException(status_code=403, detail="instructor_watches")
    current = int(session.get("step_index") or 0)
    index = current if body.step_index is None else body.step_index
    count = int(session.get("step_count") or 0)
    if count and index >= count:
        raise HTTPException(status_code=400, detail="bad_step")
    if index == current:
        _step_ready(session)
    try:
        spec = clean_diagram_spec(body.spec)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="bad_spec") from exc
    if spec is None:
        raise HTTPException(status_code=400, detail="empty_spec")
    try:
        await save_interact_diagram(
            int(org_id),
            str(session.get("session_id") or ""),
            index,
            int(current_user.id),
            _display_name(current_user),
            spec,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="unavailable") from exc
    return {"ok": True}


@router.get("/interact-diagram")
async def get_interact_diagram(
    org_id: int = Query(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, list[dict[str, Any]]]:
    """Names on this slide. Specs stay off the list."""
    session = await _live_session(org_id)
    member = getattr(current_user, "organization_id", None)
    in_class = member is not None and int(member) == int(org_id)
    if not in_class and not _is_instructor(session, current_user):
        raise HTTPException(status_code=403, detail="class_only")
    rows = await list_interact_diagrams(
        org_id,
        str(session.get("session_id") or ""),
        int(session.get("step_index") or 0),
    )
    return {"items": rows}


@router.get("/interact-diagram/{user_id}")
async def get_one_interact_diagram(
    user_id: int,
    org_id: int = Query(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """The instructor opens one student's canvas."""
    session = await _live_session(org_id)
    member = getattr(current_user, "organization_id", None)
    owns = int(user_id) == int(current_user.id) and member is not None and int(member) == int(org_id)
    if not owns and not _is_instructor(session, current_user):
        raise HTTPException(status_code=403, detail="instructor_only")
    row = await read_interact_diagram(
        org_id,
        str(session.get("session_id") or ""),
        int(session.get("step_index") or 0),
        user_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="not_found")
    return row
