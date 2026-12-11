"""Library Danmaku Endpoints.

API endpoints for danmaku comments and replies.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from services.library import LibraryService
from services.monitoring.module_activity import schedule_module_activity
from services.redis.rate_limiting.redis_rate_limiter import RedisRateLimiter
from utils.auth import get_current_user
from utils.auth.roles import is_admin
from utils.db.rls_context import RlsContext, scoped_rls_context

from .models import DanmakuCreate, DanmakuUpdate, ReplyCreate

logger = logging.getLogger(__name__)

router = APIRouter()


@asynccontextmanager
async def _moderation_rls(db: AsyncSession, user: User) -> AsyncIterator[None]:
    """Admins edit other people's danmaku; RLS lets only the author or a platform admin write."""
    if not is_admin(user):
        yield
        return
    async with scoped_rls_context(db, RlsContext.panel_superadmin(user)):
        yield


@router.get("/documents/{document_id}/danmaku")
async def get_danmaku(
    document_id: int,
    page_number: Optional[int] = Query(None, ge=1),
    selected_text: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Get danmaku for a document.

    Can filter by page_number or selected_text.
    Requires authentication.
    """
    user_id = current_user.id
    service = LibraryService(db, user_id=user_id)

    danmaku_list = await service.get_danmaku(
        document_id=document_id, page_number=page_number, selected_text=selected_text
    )

    return {"danmaku": danmaku_list}


@router.get("/danmaku/recent")
async def get_recent_danmaku(
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Get recent danmaku across all documents.

    Returns the most recent danmaku comments ordered by creation time.
    Requires authentication.
    """
    user_id = current_user.id
    service = LibraryService(db, user_id=user_id)

    danmaku_list = await service.get_recent_danmaku(limit=limit)

    return {"danmaku": danmaku_list}


@router.post("/documents/{document_id}/danmaku")
async def create_danmaku(
    document_id: int,
    data: DanmakuCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Create a danmaku comment.

    Supports both text selection mode and position mode.
    """
    # Rate limit: 1 danmaku per minute per user (prevents spam)
    rate_limiter = RedisRateLimiter()
    is_allowed, _, error_msg = await rate_limiter.check_and_record(
        category="library_danmaku_create",
        identifier=str(current_user.id),
        max_attempts=1,
        window_seconds=60,
    )
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: {error_msg}. Maximum 1 danmaku per minute.",
        )

    service = LibraryService(db, user_id=current_user.id)

    try:
        danmaku = await service.create_danmaku(
            document_id=document_id,
            content=data.content,
            page_number=data.page_number,
            position_x=data.position_x,
            position_y=data.position_y,
            selected_text=data.selected_text,
            text_bbox=data.text_bbox,
            color=data.color,
            highlight_color=data.highlight_color,
        )

        schedule_module_activity(
            user=current_user,
            module="library",
            redis_activity_type="library",
            details={"document_id": document_id, "action": "danmaku"},
            detail=f"danmaku doc={document_id} page={data.page_number}",
            usage_source="mindgraph",
            usage_action="library_engage",
            title=f"danmaku:{document_id}",
            prompt_preview=data.content,
        )
        logger.debug(
            "[Library] Danmaku created id=%s doc=%s user=%s",
            danmaku.id,
            document_id,
            current_user.id,
        )

        return {
            "id": danmaku.id,
            "message": "Danmaku created successfully",
            "danmaku": {
                "id": danmaku.id,
                "content": danmaku.content,
                "page_number": danmaku.page_number,
                "selected_text": danmaku.selected_text,
                "text_bbox": danmaku.text_bbox,
                "created_at": danmaku.created_at.isoformat() if danmaku.created_at else None,
            },
        }

    except ValueError as e:
        logger.warning(
            "[Library] Danmaku creation failed: validation error",
            extra={
                "document_id": document_id,
                "user_id": current_user.id,
                "error": str(e),
            },
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e


@router.post("/danmaku/{danmaku_id}/like")
async def toggle_like(
    danmaku_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Toggle like on a danmaku.
    """
    service = LibraryService(db, user_id=current_user.id)

    try:
        result = await service.toggle_like(danmaku_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e


@router.get("/danmaku/{danmaku_id}/replies")
async def get_replies(
    danmaku_id: int,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Get replies to a danmaku.
    Requires authentication.
    """
    service = LibraryService(db)
    replies = await service.get_replies(danmaku_id)

    return {"replies": replies}


@router.post("/danmaku/{danmaku_id}/replies")
async def create_reply(
    danmaku_id: int,
    data: ReplyCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Reply to a danmaku.
    """
    service = LibraryService(db, user_id=current_user.id)

    try:
        reply = await service.create_reply(
            danmaku_id=danmaku_id,
            content=data.content,
            parent_reply_id=data.parent_reply_id,
        )

        # Structured logging
        logger.info(
            "[Library] Reply created",
            extra={
                "reply_id": reply.id,
                "danmaku_id": danmaku_id,
                "user_id": current_user.id,
                "parent_reply_id": data.parent_reply_id,
            },
        )

        return {
            "id": reply.id,
            "message": "Reply created successfully",
            "reply": {
                "id": reply.id,
                "content": reply.content,
                "parent_reply_id": reply.parent_reply_id,
                "created_at": reply.created_at.isoformat() if reply.created_at else None,
            },
        }

    except ValueError as e:
        logger.warning(
            "[Library] Reply creation failed",
            extra={
                "danmaku_id": danmaku_id,
                "user_id": current_user.id,
                "error": str(e),
            },
        )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e


@router.patch("/danmaku/{danmaku_id}")
async def update_danmaku_position(
    danmaku_id: int,
    data: DanmakuUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Update danmaku position.

    Only the creator or admin can update position.
    """
    service = LibraryService(db, user_id=current_user.id)
    async with _moderation_rls(db, current_user):
        updated = await service.update_danmaku_position(
            danmaku_id=danmaku_id,
            position_x=data.position_x,
            position_y=data.position_y,
            is_admin=is_admin(current_user),
        )

    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Danmaku not found or you don't have permission",
        )

    return {"message": "Danmaku position updated successfully"}


@router.delete("/danmaku/{danmaku_id}")
async def delete_danmaku(
    danmaku_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Delete danmaku.

    Only the creator or admin can delete.
    """
    service = LibraryService(db, user_id=current_user.id)
    async with _moderation_rls(db, current_user):
        deleted = await service.delete_danmaku(danmaku_id, is_admin=is_admin(current_user))

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Danmaku not found or you don't have permission",
        )

    return {"message": "Danmaku deleted successfully"}


@router.delete("/danmaku/replies/{reply_id}")
async def delete_reply(
    reply_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Delete reply.

    Only the creator or admin can delete.
    """
    service = LibraryService(db, user_id=current_user.id)
    async with _moderation_rls(db, current_user):
        deleted = await service.delete_reply(reply_id, is_admin=is_admin(current_user))

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Reply not found or you don't have permission",
        )

    return {"message": "Reply deleted successfully"}
