"""School-LAN handoff for a live course download."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from models.domain.auth import User
from services.features.training.lan_pack import (
    claim_pack_file,
    clean_pack_url,
    mark_pack_have,
    push_pack_signal,
)
from services.features.training.permissions import can_lead_training, is_org_teacher_target
from services.features.training.session_store import get_session
from services.features.training.session_view import is_active_session
from utils.auth import get_current_user

router = APIRouter()


class HaveBody(BaseModel):
    """Files this browser can hand to classmates."""

    urls: list[str] = Field(default_factory=list, max_length=80)


class ClaimBody(BaseModel):
    """One course file someone still needs."""

    url: str = Field(min_length=1, max_length=500)


class SignalBody(BaseModel):
    """One WebRTC setup message. The bytes of the file never go through here."""

    to: int = Field(ge=1)
    kind: Literal["offer", "answer", "ice"]
    body: str = Field(min_length=1, max_length=8000)


async def _live_session(user: User, org_id: int, session_id: str) -> dict[str, Any]:
    if not is_org_teacher_target(user, org_id):
        if not await can_lead_training(user, org_id):
            raise HTTPException(status_code=403, detail="Training access required")
    session = await get_session(org_id)
    if session is None or not is_active_session(session):
        raise HTTPException(status_code=404, detail="Session not found")
    if str(session.get("session_id") or "") != session_id:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.post("/sessions/{session_id}/lan-pack/have")
async def post_lan_have(
    session_id: str,
    body: HaveBody,
    org_id: int = Query(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, bool]:
    """This teacher already has these course files on this device."""
    await _live_session(current_user, org_id, session_id)
    urls = [url for url in body.urls if clean_pack_url(url)]
    await mark_pack_have(org_id, session_id, int(current_user.id), urls)
    return {"ok": True}


@router.post("/sessions/{session_id}/lan-pack/claim")
async def post_lan_claim(
    session_id: str,
    body: ClaimBody,
    org_id: int = Query(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Download this file from the internet, or wait and copy it from a classmate."""
    await _live_session(current_user, org_id, session_id)
    return await claim_pack_file(org_id, session_id, int(current_user.id), body.url)


@router.post("/sessions/{session_id}/lan-pack/signal")
async def post_lan_signal(
    session_id: str,
    body: SignalBody,
    org_id: int = Query(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, bool]:
    """Pass a connection offer to one other teacher. File bytes stay on the LAN."""
    await _live_session(current_user, org_id, session_id)
    await push_pack_signal(
        org_id,
        session_id,
        int(current_user.id),
        body.to,
        body.kind,
        body.body,
    )
    return {"ok": True}
