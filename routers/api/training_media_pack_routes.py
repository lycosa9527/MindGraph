"""List the course files a live class downloads once."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from models.domain.auth import User
from services.features.training.courses.media_pack import collect_media_urls
from services.features.training.courses.play_cache import load_serialized_steps
from services.features.training.permissions import can_lead_training, is_org_teacher_target
from services.features.training.session_store import get_session
from services.features.training.session_view import is_active_session
from utils.auth import get_current_user

router = APIRouter()


@router.get("/sessions/{session_id}/media-pack")
async def training_media_pack(
    session_id: str,
    org_id: int = Query(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, list[str]]:
    """Asset URLs for the course this live session is playing."""
    if not is_org_teacher_target(current_user, org_id):
        if not await can_lead_training(current_user, org_id):
            raise HTTPException(status_code=403, detail="Training access required")
    session = await get_session(org_id)
    if session is None or not is_active_session(session):
        raise HTTPException(status_code=404, detail="Session not found")
    if str(session.get("session_id") or "") != session_id:
        raise HTTPException(status_code=404, detail="Session not found")
    course_id = str(session.get("course_id") or "")
    if not course_id:
        return {"urls": []}
    steps = await load_serialized_steps(course_id)
    return {"urls": collect_media_urls(steps, first=int(session.get("step_index") or 0))}
