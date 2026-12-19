"""
Dedicated diagram share-link routes.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from email_validator import EmailNotValidError
from email_validator import validate_email as ev_validate
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from models.domain.auth import User
from services.diagram_shares.invite_email import send_share_invite_email
from services.diagram_shares.links import (
    ensure_share_link,
    open_share_link,
    set_collaborator_edit,
    set_share_link_permission,
)
from services.redis.cache.redis_diagram_cache import get_diagram_cache
from services.redis.redis_email_storage import normalize_verification_email
from utils.auth import get_current_user

from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

router = APIRouter(tags=["diagram-share-links"])


class ShareLinkPermissionRequest(BaseModel):
    """Who may open the dedicated link."""

    permission: str = Field(..., min_length=1, max_length=20)


class ShareCollaboratorEditRequest(BaseModel):
    """Whether one recipient may edit."""

    can_edit: bool


class ShareInviteEmailRequest(BaseModel):
    """Recipient address for a share-link invite."""

    email: str = Field(..., min_length=3, max_length=255)


async def _invalidate_lists(user_ids: set[int]) -> None:
    cache = get_diagram_cache()
    for user_id in user_ids:
        await cache.invalidate_user_list(user_id)


def _collaborator_ids(payload: dict[str, object]) -> set[int]:
    collaborators = payload.get("collaborators")
    if not isinstance(collaborators, list):
        return set()
    ids: set[int] = set()
    for person in collaborators:
        if isinstance(person, dict) and "id" in person:
            ids.add(int(person["id"]))
    return ids


@router.get("/diagrams/{diagram_id}/share-link")
async def get_diagram_share_link(
    diagram_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Create the dedicated link when needed and return the share panel payload."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagram_shares", identifier, max_requests=60, window_seconds=60)
    payload, error = await ensure_share_link(current_user, diagram_id)
    if payload is None:
        if error == "missing":
            raise HTTPException(status_code=404, detail="Diagram not found")
        raise HTTPException(status_code=400, detail="Failed to create share link")
    return payload


@router.put("/diagrams/{diagram_id}/share-link")
async def put_diagram_share_link(
    diagram_id: str,
    body: ShareLinkPermissionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Change the dedicated-link permission."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagram_shares", identifier, max_requests=30, window_seconds=60)
    before, before_error = await ensure_share_link(current_user, diagram_id)
    if before is None:
        if before_error == "missing":
            raise HTTPException(status_code=404, detail="Diagram not found")
        raise HTTPException(status_code=400, detail="Failed to load share link")
    ok, error, payload = await set_share_link_permission(current_user, diagram_id, body.permission)
    if not ok or payload is None:
        if error == "missing":
            raise HTTPException(status_code=404, detail="Diagram not found")
        if error == "invalid":
            raise HTTPException(status_code=400, detail="Invalid share permission")
        raise HTTPException(status_code=400, detail="Failed to update share link")
    affected = {int(current_user.id)} | _collaborator_ids(before) | _collaborator_ids(payload)
    await _invalidate_lists(affected)
    return payload


@router.patch("/diagrams/{diagram_id}/shares/{user_id}")
async def patch_diagram_share_edit(
    diagram_id: str,
    user_id: int,
    body: ShareCollaboratorEditRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, bool]:
    """Set whether one recipient may edit this diagram."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagram_shares", identifier, max_requests=30, window_seconds=60)
    ok, error = await set_collaborator_edit(current_user, diagram_id, user_id, body.can_edit)
    if not ok:
        if error == "missing":
            raise HTTPException(status_code=404, detail="Diagram not found")
        raise HTTPException(status_code=400, detail="Failed to update collaborator")
    await _invalidate_lists({int(current_user.id), int(user_id)})
    return {"success": True}


@router.post("/diagrams/{diagram_id}/share-link/email")
async def post_diagram_share_link_email(
    diagram_id: str,
    body: ShareInviteEmailRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Email the dedicated share link to one recipient."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "diagram_share_email",
        identifier,
        max_requests=10,
        window_seconds=60,
    )
    try:
        validated = ev_validate(body.email.strip(), check_deliverability=False)
        to_email = normalize_verification_email(validated.normalized)
    except EmailNotValidError as exc:
        raise HTTPException(status_code=400, detail="Invalid email") from exc
    ok, error, refreshed = await send_share_invite_email(current_user, diagram_id, to_email, request)
    if not ok or refreshed is None:
        if error == "missing":
            raise HTTPException(status_code=404, detail="Diagram not found")
        if error == "self":
            raise HTTPException(status_code=400, detail="self")
        if error == "not_configured":
            raise HTTPException(status_code=503, detail="Share email is not configured")
        if error == "send_failed":
            raise HTTPException(status_code=502, detail="Failed to send share email")
        raise HTTPException(status_code=400, detail="Failed to send share email")
    granted = refreshed.get("granted_user_id")
    affected = {int(current_user.id)}
    if isinstance(granted, int):
        affected.add(granted)
        refreshed.pop("granted_user_id", None)
    await _invalidate_lists(affected)
    return refreshed


@router.post("/diagram-share-links/{token}/open")
async def post_open_diagram_share_link(
    token: str,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Open a dedicated link and grant library access when the permission allows it."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagram_shares", identifier, max_requests=30, window_seconds=60)
    diagram_id, error = await open_share_link(current_user, token)
    if diagram_id is None:
        if error == "forbidden":
            raise HTTPException(status_code=403, detail="This link is limited to specified people")
        if error == "failed":
            raise HTTPException(status_code=400, detail="Failed to open share link")
        raise HTTPException(status_code=404, detail="Share link not found")
    await _invalidate_lists({int(current_user.id)})
    return {"diagram_id": diagram_id}
