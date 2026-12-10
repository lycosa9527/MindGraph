"""Live class room: followers raise a hand, ask, comment, or send danmu."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from models.domain.auth import User
from services.features.training.constants import ACTIVE_STATES
from services.features.training.room_chat import (
    RoomRejected,
    clean_room_name,
    post_room_message,
    read_room,
    room_post_allowed,
)
from services.features.training.session_store import get_session
from utils.auth import get_current_user

router = APIRouter()

RoomKind = Literal["hand", "hand_down", "question", "comment", "danmu", "emoji"]
_STATUS = {
    "class_only": 403,
    "instructor_watches": 403,
    "bad_kind": 400,
    "bad_emoji": 400,
    "empty": 400,
    "rate_limited": 429,
    "unavailable": 503,
}


class RoomBody(BaseModel):
    """One student action in the live class."""

    kind: RoomKind
    text: str = Field(default="", max_length=200)


def _display_name(user: User) -> str:
    display = getattr(user, "display_name", None)
    if isinstance(display, str) and display.strip():
        return display
    name = getattr(user, "name", None)
    if isinstance(name, str) and name.strip():
        return name
    return f"User {int(user.id)}"


def _is_instructor(session: dict[str, Any], user: User) -> bool:
    instructor_id = session.get("instructor_id")
    return instructor_id is not None and int(instructor_id) == int(user.id)


def _in_class(user: User, org_id: int) -> bool:
    member = getattr(user, "organization_id", None)
    return member is not None and int(member) == int(org_id)


async def _live_session(org_id: int, session_id: str) -> dict[str, Any]:
    session = await get_session(org_id)
    if session is None or session.get("state") not in ACTIVE_STATES:
        raise HTTPException(status_code=409, detail="no_live_session")
    if str(session.get("session_id") or "") != session_id:
        raise HTTPException(status_code=404, detail="not_found")
    return session


def _http_for_room(exc: RoomRejected) -> HTTPException:
    status = _STATUS.get(exc.code, 400)
    return HTTPException(status_code=status, detail=exc.code)


@router.post("/sessions/{session_id}/room")
async def post_room(
    session_id: str,
    body: RoomBody,
    org_id: int = Query(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """A classmate sends a hand, a question, a comment, a danmu, or an emoji."""
    session = await _live_session(org_id, session_id)
    instructor = _is_instructor(session, current_user)
    denied = room_post_allowed(kind=body.kind, instructor=instructor, in_class=_in_class(current_user, org_id))
    if denied:
        raise HTTPException(status_code=_STATUS.get(denied, 400), detail=denied)
    try:
        message = await post_room_message(
            org_id,
            session_id,
            user_id=int(current_user.id),
            name=clean_room_name(_display_name(current_user), int(current_user.id)),
            kind=body.kind,
            text=body.text,
        )
    except RoomRejected as exc:
        raise _http_for_room(exc) from exc
    return {"ok": True, "message": message}


@router.get("/sessions/{session_id}/room")
async def get_room(
    session_id: str,
    org_id: int = Query(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Chat history and hands still up. Flying danmu is not replayed."""
    session = await _live_session(org_id, session_id)
    if not _is_instructor(session, current_user) and not _in_class(current_user, org_id):
        raise HTTPException(status_code=403, detail="class_only")
    return await read_room(org_id, session_id)
