"""My library membership for MindMate conversations."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from models.domain.auth import User
from models.domain.library_conversations import LibraryConversation, LibraryConversationBackfill
from services.utils.error_types import DATABASE_ERRORS
from utils.auth import get_current_user
from utils.db.session_open import user_rls_session

from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

logger = logging.getLogger(__name__)

router = APIRouter(tags=["library-conversations"])

_MAX_CONVERSATION_ID = 128


class LibraryConversationBackfillRequest(BaseModel):
    """Conversation ids that already existed before opt-in library membership."""

    conversation_ids: list[str] = Field(default_factory=list)


def _clean_conversation_id(raw: str) -> str:
    """Return a trimmed conversation id or raise 400."""
    conversation_id = raw.strip()
    if not conversation_id or len(conversation_id) > _MAX_CONVERSATION_ID:
        raise HTTPException(status_code=400, detail="Invalid conversation id")
    return conversation_id


@router.get("/my-library/conversations")
async def list_library_conversations(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Return conversation ids kept in My library, and whether backfill already ran."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("library_conversations", identifier, max_requests=100, window_seconds=60)
    try:
        async with user_rls_session(int(current_user.id)) as db:
            rows = (
                await db.execute(
                    select(LibraryConversation.conversation_id).where(
                        LibraryConversation.user_id == int(current_user.id)
                    )
                )
            ).all()
            backfilled = (
                await db.execute(
                    select(LibraryConversationBackfill.user_id).where(
                        LibraryConversationBackfill.user_id == int(current_user.id)
                    )
                )
            ).scalar_one_or_none()
    except DATABASE_ERRORS as exc:
        logger.error("Failed to list library conversations: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to list library conversations") from exc
    return {
        "ids": [str(row[0]) for row in rows if row[0]],
        "backfilled": backfilled is not None,
    }


@router.post("/my-library/conversations/backfill")
async def backfill_library_conversations(
    payload: LibraryConversationBackfillRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Ignore historical chat ids. Membership is only created by an explicit save."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("library_conversations", identifier, max_requests=20, window_seconds=60)
    _ = payload
    user_id = int(current_user.id)
    try:
        async with user_rls_session(user_id) as db:
            rows = (
                await db.execute(
                    select(LibraryConversation.conversation_id).where(LibraryConversation.user_id == user_id)
                )
            ).all()
    except DATABASE_ERRORS as exc:
        logger.error("Failed to read library conversations: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to backfill library conversations") from exc
    return {"ids": [str(row[0]) for row in rows if row[0]], "backfilled": True}


@router.put("/my-library/conversations/{conversation_id}")
async def save_library_conversation(
    conversation_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Keep one MindMate conversation in My library."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("library_conversations", identifier, max_requests=100, window_seconds=60)
    cleaned = _clean_conversation_id(conversation_id)
    user_id = int(current_user.id)
    try:
        async with user_rls_session(user_id) as db:
            await db.execute(
                pg_insert(LibraryConversation)
                .values(
                    user_id=user_id,
                    conversation_id=cleaned,
                    saved_at=datetime.now(UTC),
                )
                .on_conflict_do_nothing(index_elements=["user_id", "conversation_id"])
            )
            await db.commit()
    except DATABASE_ERRORS as exc:
        logger.error("Failed to save library conversation: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to save library conversation") from exc
    return {"success": True, "conversation_id": cleaned}


@router.delete("/my-library/conversations/{conversation_id}")
async def remove_library_conversation(
    conversation_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Drop one MindMate conversation from My library. The chat stays in history."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("library_conversations", identifier, max_requests=100, window_seconds=60)
    cleaned = _clean_conversation_id(conversation_id)
    user_id = int(current_user.id)
    try:
        async with user_rls_session(user_id) as db:
            await db.execute(
                delete(LibraryConversation).where(
                    LibraryConversation.user_id == user_id,
                    LibraryConversation.conversation_id == cleaned,
                )
            )
            await db.commit()
    except DATABASE_ERRORS as exc:
        logger.error("Failed to remove library conversation: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to remove library conversation") from exc
    return {"success": True, "conversation_id": cleaned}
