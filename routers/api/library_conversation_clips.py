"""My library conversation-excerpt API."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import defer

from models.domain.library_conversation_clips import (
    LibraryConversationClip,
    generate_conversation_clip_uuid,
)
from models.responses import (
    LibraryConversationClipDetail,
    LibraryConversationClipItem,
    LibraryConversationClipListResponse,
    LibraryConversationClipMessage,
)
from services.mindmate.library_conversation_clip import (
    MAX_CONVERSATION_CLIPS_PER_USER,
    normalize_conversation_clip_messages,
    sanitize_conversation_clip_title,
)
from services.utils.typing_helpers import result_rowcount
from utils.auth import get_current_user
from utils.db.session_open import user_rls_session

from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

logger = logging.getLogger(__name__)

router = APIRouter(tags=["library-conversation-clips"])


class LibraryConversationClipMessageIn(BaseModel):
    """One selected private-chat turn."""

    role: str = Field(..., description="user or assistant")
    content: str = Field(..., description="Visible message text")


class LibraryConversationClipCreate(BaseModel):
    """Payload for saving a conversation excerpt."""

    title: str = Field("", description="Display title")
    messages: list[LibraryConversationClipMessageIn] = Field(default_factory=list)


class LibraryConversationClipRename(BaseModel):
    """Payload for renaming a conversation excerpt."""

    title: str = Field(..., description="Display title")


def _clip_item(row: LibraryConversationClip) -> LibraryConversationClipItem:
    return LibraryConversationClipItem(
        id=row.id,
        title=row.title,
        message_count=row.message_count,
        created_at=row.created_at or datetime.now(UTC),
        updated_at=row.updated_at or datetime.now(UTC),
    )


def _clip_detail(row: LibraryConversationClip) -> LibraryConversationClipDetail:
    messages = row.messages if isinstance(row.messages, list) else []
    cleaned: list[LibraryConversationClipMessage] = []
    for item in messages:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "")
        content = str(item.get("content") or "")
        if role in {"user", "assistant"} and content:
            cleaned.append(LibraryConversationClipMessage(role=role, content=content))
    return LibraryConversationClipDetail(
        id=row.id,
        title=row.title,
        message_count=row.message_count,
        messages=cleaned,
        created_at=row.created_at or datetime.now(UTC),
        updated_at=row.updated_at or datetime.now(UTC),
    )


async def _owned_clip(user_id: int, clip_id: str) -> LibraryConversationClip | None:
    async with user_rls_session(user_id) as db:
        return await db.scalar(
            select(LibraryConversationClip).where(
                LibraryConversationClip.id == clip_id,
                LibraryConversationClip.user_id == user_id,
            )
        )


@router.get("/library-conversation-clips", response_model=LibraryConversationClipListResponse)
async def list_library_conversation_clips(
    request: Request,
    current_user=Depends(get_current_user),
) -> LibraryConversationClipListResponse:
    """List the current user's saved conversation excerpts."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_conversation_clips",
        identifier,
        max_requests=100,
        window_seconds=60,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            result = await db.execute(
                select(LibraryConversationClip)
                .options(defer(LibraryConversationClip.messages))
                .where(LibraryConversationClip.user_id == current_user.id)
                .order_by(LibraryConversationClip.updated_at.desc())
            )
            rows = list(result.scalars().all())
    except SQLAlchemyError as exc:
        logger.error("[LibraryConversationClips] list failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to list conversation excerpts") from exc
    return LibraryConversationClipListResponse(clips=[_clip_item(row) for row in rows])


@router.post("/library-conversation-clips", response_model=LibraryConversationClipItem)
async def save_library_conversation_clip(
    payload: LibraryConversationClipCreate,
    request: Request,
    current_user=Depends(get_current_user),
) -> LibraryConversationClipItem:
    """Save selected private-chat turns into My library."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_conversation_clips",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    try:
        messages = normalize_conversation_clip_messages([item.model_dump() for item in payload.messages])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    now = datetime.now(UTC)
    row = LibraryConversationClip(
        id=generate_conversation_clip_uuid(),
        user_id=current_user.id,
        title=sanitize_conversation_clip_title(payload.title),
        message_count=len(messages),
        messages=messages,
        created_at=now,
        updated_at=now,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            count = await db.scalar(
                select(func.count())
                .select_from(LibraryConversationClip)
                .where(LibraryConversationClip.user_id == current_user.id)
            )
            if int(count or 0) >= MAX_CONVERSATION_CLIPS_PER_USER:
                raise HTTPException(status_code=400, detail="Conversation excerpt library is full")
            db.add(row)
            await db.commit()
            await db.refresh(row)
    except SQLAlchemyError as exc:
        logger.error("[LibraryConversationClips] save failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to save conversation excerpt") from exc
    return _clip_item(row)


@router.get("/library-conversation-clips/{clip_id}", response_model=LibraryConversationClipDetail)
async def get_library_conversation_clip(
    clip_id: str,
    request: Request,
    current_user=Depends(get_current_user),
) -> LibraryConversationClipDetail:
    """Return one saved conversation excerpt."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_conversation_clips",
        identifier,
        max_requests=60,
        window_seconds=60,
    )
    try:
        row = await _owned_clip(current_user.id, clip_id)
    except SQLAlchemyError as exc:
        logger.error("[LibraryConversationClips] get failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to load conversation excerpt") from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Conversation excerpt not found")
    return _clip_detail(row)


@router.patch("/library-conversation-clips/{clip_id}", response_model=LibraryConversationClipItem)
async def rename_library_conversation_clip(
    clip_id: str,
    payload: LibraryConversationClipRename,
    request: Request,
    current_user=Depends(get_current_user),
) -> LibraryConversationClipItem:
    """Rename a saved conversation excerpt."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_conversation_clips",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    title = sanitize_conversation_clip_title(payload.title)
    try:
        async with user_rls_session(current_user.id) as db:
            row = await db.scalar(
                select(LibraryConversationClip).where(
                    LibraryConversationClip.id == clip_id,
                    LibraryConversationClip.user_id == current_user.id,
                )
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Conversation excerpt not found")
            row.title = title
            row.updated_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(row)
            return _clip_item(row)
    except SQLAlchemyError as exc:
        logger.error("[LibraryConversationClips] rename failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to rename conversation excerpt") from exc


@router.delete("/library-conversation-clips/{clip_id}")
async def delete_library_conversation_clip(
    clip_id: str,
    request: Request,
    current_user=Depends(get_current_user),
) -> dict[str, bool]:
    """Delete a saved conversation excerpt."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_conversation_clips",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            result = await db.execute(
                delete(LibraryConversationClip).where(
                    LibraryConversationClip.id == clip_id,
                    LibraryConversationClip.user_id == current_user.id,
                )
            )
            if result_rowcount(result) == 0:
                raise HTTPException(status_code=404, detail="Conversation excerpt not found")
            await db.commit()
    except SQLAlchemyError as exc:
        logger.error("[LibraryConversationClips] delete failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to delete conversation excerpt") from exc
    return {"ok": True}
