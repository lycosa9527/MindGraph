"""
Message Endpoints
===================

Channel messages, topic messages, edit and delete.

Mirrors Zulip's ``zerver/views/message_send.py`` and
``zerver/views/message_edit.py`` — thin endpoint handlers that
delegate to the service layer after membership verification.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.domain.workshop_chat import ChatTopic
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from routers.features.workshop_chat.dependencies import (
    access_channel,
    access_channel_message,
    filter_accessible_message_ids,
    parse_batch_message_ids,
    require_membership_unless_announce,
    require_membership_unless_open_post,
    require_post_permission,
)
from routers.features.workshop_chat.schemas import (
    EditMessageRequest,
    SendMessageRequest,
)
from services.monitoring.module_activity import schedule_module_activity
from services.features.workshop_chat import (
    file_service,
    message_service,
    reaction_service,
    star_service,
)
from services.features.workshop_chat.mention_resolution import (
    MentionResolutionError,
)
from services.features.workshop_chat.message_service import MessageNarrowError
from services.features.workshop_chat_ws_manager import chat_ws_manager
from utils.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


# ── Channel Messages ─────────────────────────────────────────────


@router.get("/channels/{channel_id}/messages")
async def get_channel_messages(
    channel_id: int,
    anchor: int = 0,
    num_before: int = 50,
    num_after: int = 0,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Get general channel messages (not tied to a topic)."""
    channel = await access_channel(db, channel_id, current_user)
    await require_membership_unless_announce(db, channel, current_user.id)
    return await message_service.get_channel_messages(
        db,
        channel_id,
        anchor=anchor,
        num_before=num_before,
        num_after=num_after,
    )


@router.get("/channels/{channel_id}/messages/search")
async def search_channel_messages(
    channel_id: int,
    q: str,
    request: Request,
    topic_id: Optional[int] = None,
    limit: int = 40,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Search message bodies within a channel; optional topic narrow (Zulip-style)."""
    await check_endpoint_rate_limit(
        "workshop_chat_search",
        get_rate_limit_identifier(current_user, request),
        max_requests=30,
        window_seconds=60,
    )
    channel = await access_channel(db, channel_id, current_user)
    await require_membership_unless_announce(db, channel, current_user.id)
    if topic_id is not None:
        topic_result = await db.execute(
            select(ChatTopic).where(
                ChatTopic.id == topic_id,
                ChatTopic.channel_id == channel_id,
            )
        )
        topic = topic_result.scalar_one_or_none()
        if not topic:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Topic not found in this channel",
            )
    return await message_service.search_messages(
        db,
        channel_id,
        q,
        topic_id=topic_id,
        limit=limit,
    )


@router.post("/channels/{channel_id}/messages", status_code=status.HTTP_201_CREATED)
async def send_channel_message(
    channel_id: int,
    body: SendMessageRequest,
    request: Request,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Send a general channel message."""
    await check_endpoint_rate_limit(
        "workshop_chat_send",
        get_rate_limit_identifier(current_user, request),
        max_requests=60,
        window_seconds=60,
    )
    channel = await access_channel(db, channel_id, current_user)
    await require_membership_unless_open_post(db, channel, current_user.id)
    require_post_permission(channel, current_user)
    try:
        result = await message_service.send_message(
            db,
            channel_id,
            current_user.id,
            body.content,
            message_type=body.message_type,
            parent_id=body.parent_id,
        )
    except MessageNarrowError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except MentionResolutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "invalid_mentions",
                "unknown": exc.unknown_names,
                "ambiguous": exc.ambiguous_names,
            },
        ) from exc
    schedule_module_activity(
        user=current_user,
        module="workshop",
        redis_activity_type="workshop_chat",
        details={"channel_id": channel_id, "content_len": len(body.content)},
        detail=f"channel={channel_id}",
        usage_source="mindgraph",
        usage_action="workshop_chat",
        title=f"channel:{channel_id}",
    )
    await chat_ws_manager.broadcast_to_channel(
        channel_id,
        {
            "type": "channel_message",
            "channel_id": channel_id,
            "message": result,
        },
        exclude_user=current_user.id,
    )
    return result


# ── Topic Messages ────────────────────────────────────────────────


@router.get("/channels/{channel_id}/topics/{topic_id}/messages")
async def get_topic_messages(
    channel_id: int,
    topic_id: int,
    anchor: int = 0,
    num_before: int = 50,
    num_after: int = 0,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Get messages for a specific topic."""
    channel = await access_channel(db, channel_id, current_user)
    await require_membership_unless_announce(db, channel, current_user.id)
    return await message_service.get_topic_messages(
        db,
        topic_id,
        channel_id,
        anchor=anchor,
        num_before=num_before,
        num_after=num_after,
    )


@router.post(
    "/channels/{channel_id}/topics/{topic_id}/messages",
    status_code=status.HTTP_201_CREATED,
)
async def send_topic_message(
    channel_id: int,
    topic_id: int,
    body: SendMessageRequest,
    request: Request,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Send a message to a topic."""
    await check_endpoint_rate_limit(
        "workshop_chat_send",
        get_rate_limit_identifier(current_user, request),
        max_requests=60,
        window_seconds=60,
    )
    channel = await access_channel(db, channel_id, current_user)
    await require_membership_unless_open_post(db, channel, current_user.id)
    require_post_permission(channel, current_user)
    try:
        result = await message_service.send_message(
            db,
            channel_id,
            current_user.id,
            body.content,
            topic_id=topic_id,
            message_type=body.message_type,
            parent_id=body.parent_id,
        )
    except MessageNarrowError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except MentionResolutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "invalid_mentions",
                "unknown": exc.unknown_names,
                "ambiguous": exc.ambiguous_names,
            },
        ) from exc
    schedule_module_activity(
        user=current_user,
        module="workshop",
        redis_activity_type="workshop_chat",
        details={
            "channel_id": channel_id,
            "topic_id": topic_id,
            "content_len": len(body.content),
        },
        detail=f"channel={channel_id} topic={topic_id}",
        usage_source="mindgraph",
        usage_action="workshop_chat",
        title=f"topic:{topic_id}",
    )
    await chat_ws_manager.broadcast_to_channel(
        channel_id,
        {
            "type": "topic_message",
            "channel_id": channel_id,
            "topic_id": topic_id,
            "message": result,
        },
        exclude_user=current_user.id,
    )
    return result


# ── Edit / Delete ─────────────────────────────────────────────────


@router.put("/messages/{message_id}")
async def edit_message(
    message_id: int,
    body: EditMessageRequest,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Edit a message (sender only)."""
    await access_channel_message(db, message_id, current_user)
    try:
        result = await message_service.edit_message(
            db,
            message_id,
            current_user.id,
            body.content,
        )
    except MentionResolutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "invalid_mentions",
                "unknown": exc.unknown_names,
                "ambiguous": exc.ambiguous_names,
            },
        ) from exc
    if not result:
        raise HTTPException(status_code=404, detail="Message not found or not yours")
    await chat_ws_manager.broadcast_to_channel(
        result["channel_id"],
        {
            "type": "message_edited",
            "channel_id": result["channel_id"],
            "topic_id": result.get("topic_id"),
            "message": result,
        },
    )
    return result


@router.delete("/messages/{message_id}")
async def delete_message(
    message_id: int,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Soft-delete a message (sender or org/realm moderator)."""
    message, channel = await access_channel_message(db, message_id, current_user)
    success = await message_service.delete_message(db, message_id, current_user)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found or not permitted",
        )
    await chat_ws_manager.broadcast_to_channel(
        channel.id,
        {
            "type": "message_deleted",
            "channel_id": channel.id,
            "topic_id": message.topic_id,
            "message_id": message_id,
        },
    )
    return {"ok": True}


# ── Star / Bookmark ───────────────────────────────────────────────


@router.post("/messages/{message_id}/star")
async def toggle_star(
    message_id: int,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Star or unstar a message."""
    await access_channel_message(db, message_id, current_user)
    return await star_service.toggle_star(db, message_id, current_user.id)


@router.get("/starred")
async def get_starred_messages(
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """List the current user's starred messages."""
    return await star_service.get_starred_messages(
        db,
        current_user.id,
        limit=limit,
        offset=offset,
    )


# ── Batch Endpoints (for feed rendering) ─────────────────────────


@router.get("/messages/reactions/batch")
async def get_reactions_batch(
    ids: str,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Batch-fetch grouped reactions for multiple messages."""
    raw_ids = parse_batch_message_ids(ids)
    message_ids = await filter_accessible_message_ids(db, current_user, raw_ids)
    return await reaction_service.get_reactions_batch(db, message_ids)


@router.get("/messages/starred/batch")
async def get_starred_batch(
    ids: str,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Return which of the given message IDs are starred by the user."""
    raw_ids = parse_batch_message_ids(ids)
    message_ids = await filter_accessible_message_ids(db, current_user, raw_ids)
    return list(await star_service.is_starred_batch(db, message_ids, current_user.id))


@router.get("/messages/attachments/batch")
async def get_attachments_batch(
    ids: str,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Batch-fetch attachments for multiple messages."""
    raw_ids = parse_batch_message_ids(ids)
    message_ids = await filter_accessible_message_ids(db, current_user, raw_ids)
    return await file_service.get_attachments_batch(db, message_ids)
