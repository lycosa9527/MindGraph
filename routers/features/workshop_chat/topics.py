"""
Topic Endpoints
=================

Topic CRUD for conversation threads within channels.

Topics are lightweight labels (Zulip-style).  Heavyweight operations
(resolve, set deadline) are now channel-level — see ``channels.py``.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from routers.features.workshop_chat.conditional_list_response import (
    workshop_list_json_response,
)
from routers.features.workshop_chat.dependencies import (
    access_channel,
    require_membership,
    require_membership_unless_announce,
    require_post_permission,
)
from routers.features.workshop_chat.schemas import (
    CreateTopicRequest,
    MoveTopicRequest,
    RenameTopicRequest,
    SetTopicVisibilityRequest,
    UpdateTopicRequest,
)
from services.features.workshop_chat import message_service, topic_service
from services.features.workshop_chat.workshop_list_etag import topics_list_etag
from services.features.workshop_chat_ws_manager import chat_ws_manager
from utils.auth import can_moderate_workshop_channel, get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


def _may_mutate_topic(
    current_user: User,
    channel,
    topic,
) -> bool:
    """Topic author, channel creator, or org/realm moderator (Zulip-style)."""
    if topic.created_by == current_user.id:
        return True
    if channel.created_by == current_user.id:
        return True
    return can_moderate_workshop_channel(current_user, channel)


@router.get("/channels/{channel_id}/topics")
async def list_topics(
    request: Request,
    channel_id: int,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """List topics (conversations) in a channel."""
    channel = await access_channel(db, channel_id, current_user)
    await require_membership_unless_announce(db, channel, current_user.id)
    etag = await topics_list_etag(db, channel_id, current_user.id)
    topics_data = await topic_service.list_topics(
        db,
        channel_id,
        user_id=current_user.id,
    )
    return workshop_list_json_response(request, etag, lambda: topics_data)


@router.post("/channels/{channel_id}/topics", status_code=status.HTTP_201_CREATED)
async def create_topic(
    channel_id: int,
    body: CreateTopicRequest,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Create a topic (channel members; announce channel is admin-only)."""
    channel = await access_channel(db, channel_id, current_user)
    await require_membership(db, channel_id, current_user.id)
    require_post_permission(channel, current_user)
    result = await topic_service.create_topic(
        db,
        channel_id,
        body.title,
        current_user.id,
        description=body.description,
    )
    await chat_ws_manager.broadcast_to_channel(
        channel_id,
        {
            "type": "topic_updated",
            "channel_id": channel_id,
            "topic": result,
        },
    )
    return result


@router.get("/channels/{channel_id}/topics/{topic_id}")
async def get_topic_detail(
    channel_id: int,
    topic_id: int,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Get topic detail with recent messages."""
    channel = await access_channel(db, channel_id, current_user)
    await require_membership_unless_announce(db, channel, current_user.id)
    topic = await topic_service.get_topic(db, topic_id)
    if not topic or topic.channel_id != channel_id:
        raise HTTPException(status_code=404, detail="Topic not found")
    topic_data = await topic_service.list_topics(db, channel_id)
    match = next((t for t in topic_data if t["id"] == topic_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Topic not found")
    recent_msgs = await message_service.get_topic_messages(
        db,
        topic_id,
        channel_id,
        num_before=30,
    )
    match["recent_messages"] = recent_msgs
    return match


@router.put("/channels/{channel_id}/topics/{topic_id}")
async def update_topic(
    channel_id: int,
    topic_id: int,
    body: UpdateTopicRequest,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Update topic (creator, channel creator, or moderator)."""
    channel = await access_channel(db, channel_id, current_user)
    topic = await topic_service.get_topic(db, topic_id)
    if not topic or topic.channel_id != channel_id:
        raise HTTPException(status_code=404, detail="Topic not found")
    if not _may_mutate_topic(current_user, channel, topic):
        raise HTTPException(status_code=403, detail="Permission denied")
    if not can_moderate_workshop_channel(current_user, channel):
        await require_membership(db, channel_id, current_user.id)
    result = await topic_service.update_topic(
        db,
        topic_id,
        title=body.title,
        description=body.description,
    )
    if result:
        await chat_ws_manager.broadcast_to_channel(
            channel_id,
            {
                "type": "topic_updated",
                "channel_id": channel_id,
                "topic": result,
            },
        )
    return result


# ── Move ─────────────────────────────────────────────────────────


@router.post("/channels/{channel_id}/topics/{topic_id}/move")
async def move_topic(
    channel_id: int,
    topic_id: int,
    body: MoveTopicRequest,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Move a topic to another channel (creator, channel owner, or moderator)."""
    channel = await access_channel(db, channel_id, current_user)
    topic = await topic_service.get_topic(db, topic_id)
    if not topic or topic.channel_id != channel_id:
        raise HTTPException(status_code=404, detail="Topic not found")
    if not _may_mutate_topic(current_user, channel, topic):
        raise HTTPException(status_code=403, detail="Permission denied")
    if not can_moderate_workshop_channel(current_user, channel):
        await require_membership(db, channel_id, current_user.id)
    await access_channel(db, body.target_channel_id, current_user)
    result = await topic_service.move_topic(db, topic_id, body.target_channel_id)
    if result:
        moved_payload = {
            "type": "topic_moved",
            "channel_id": channel_id,
            "target_channel_id": body.target_channel_id,
            "topic_id": topic_id,
        }
        await chat_ws_manager.broadcast_to_channel(channel_id, moved_payload)
        if body.target_channel_id != channel_id:
            await chat_ws_manager.broadcast_to_channel(
                body.target_channel_id,
                moved_payload,
            )
    return result


# ── Rename ───────────────────────────────────────────────────────


@router.post("/channels/{channel_id}/topics/{topic_id}/rename")
async def rename_topic(
    channel_id: int,
    topic_id: int,
    body: RenameTopicRequest,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Rename a topic (creator, channel owner, or moderator)."""
    channel = await access_channel(db, channel_id, current_user)
    topic = await topic_service.get_topic(db, topic_id)
    if not topic or topic.channel_id != channel_id:
        raise HTTPException(status_code=404, detail="Topic not found")
    if not _may_mutate_topic(current_user, channel, topic):
        raise HTTPException(status_code=403, detail="Permission denied")
    if not can_moderate_workshop_channel(current_user, channel):
        await require_membership(db, channel_id, current_user.id)
    result = await topic_service.rename_topic(db, topic_id, body.title)
    if result:
        await chat_ws_manager.broadcast_to_channel(
            channel_id,
            {
                "type": "topic_updated",
                "channel_id": channel_id,
                "topic": result,
            },
        )
    return result


# ── Delete ───────────────────────────────────────────────────────


@router.delete("/channels/{channel_id}/topics/{topic_id}")
async def delete_topic(
    channel_id: int,
    topic_id: int,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Delete a topic (creator, channel owner, or moderator)."""
    channel = await access_channel(db, channel_id, current_user)
    topic = await topic_service.get_topic(db, topic_id)
    if not topic or topic.channel_id != channel_id:
        raise HTTPException(status_code=404, detail="Topic not found")
    if not _may_mutate_topic(current_user, channel, topic):
        raise HTTPException(status_code=403, detail="Permission denied")
    if not can_moderate_workshop_channel(current_user, channel):
        await require_membership(db, channel_id, current_user.id)
    await topic_service.delete_topic(db, topic_id)
    await chat_ws_manager.broadcast_to_channel(
        channel_id,
        {
            "type": "topic_deleted",
            "channel_id": channel_id,
            "topic_id": topic_id,
        },
    )
    return {"ok": True}


# ── Mark as read ─────────────────────────────────────────────────


@router.post("/channels/{channel_id}/topics/{topic_id}/read")
async def mark_topic_read(
    channel_id: int,
    topic_id: int,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Mark a topic as read for the current user."""
    channel = await access_channel(db, channel_id, current_user)
    await require_membership_unless_announce(db, channel, current_user.id)
    return await topic_service.mark_topic_read(db, topic_id, current_user.id)


# ── Visibility preference ────────────────────────────────────────


@router.post("/channels/{channel_id}/topics/{topic_id}/visibility")
async def set_topic_visibility(
    channel_id: int,
    topic_id: int,
    body: SetTopicVisibilityRequest,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Set user's visibility preference for a topic (mute/follow/inherit)."""
    await access_channel(db, channel_id, current_user)
    await require_membership(db, channel_id, current_user.id)
    topic = await topic_service.get_topic(db, topic_id)
    if not topic or topic.channel_id != channel_id:
        raise HTTPException(status_code=404, detail="Topic not found")
    try:
        return await topic_service.set_visibility(
            db,
            topic_id,
            current_user.id,
            body.visibility_policy,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
