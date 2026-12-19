"""
Local MindMate conversation rows when the Dify list cannot be reached.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Dict, List

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.token_usage import TokenUsage
from models.domain.user_usage_activity import UserUsageActivity
from utils.dify_mindmate_user_id import mindmate_dify_user_id

_MINDMATE_REQUEST_TYPE = "mindmate"
_TITLE_MAX = 80


def conversation_fallback_title(title: str | None, preview: str | None) -> str:
    """Prefer a stored title, then the latest prompt preview."""
    for raw in (title, preview):
        text = (raw or "").strip()
        if text:
            return text[:_TITLE_MAX]
    return ""


def _unix_seconds(value: datetime | None) -> int:
    """Convert a stored timestamp to Unix seconds."""
    if value is None:
        return 0
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return int(value.timestamp())


async def list_local_mindmate_conversations(
    db: AsyncSession,
    user: User,
    *,
    limit: int,
) -> List[Dict[str, Any]]:
    """Return recent MindMate conversations recorded in local usage tables."""
    page_size = max(1, min(limit, 100))
    latest = (
        select(
            TokenUsage.conversation_id.label("conversation_id"),
            func.min(TokenUsage.created_at).label("created_at"),
            func.max(TokenUsage.created_at).label("updated_at"),
        )
        .where(
            TokenUsage.user_id == user.id,
            TokenUsage.request_type == _MINDMATE_REQUEST_TYPE,
            TokenUsage.conversation_id.is_not(None),
        )
        .group_by(TokenUsage.conversation_id)
        .order_by(func.max(TokenUsage.created_at).desc())
        .limit(page_size)
    )
    rows = (await db.execute(latest)).all()
    if not rows:
        return []

    conversation_ids = [str(row.conversation_id) for row in rows if row.conversation_id]
    activity_rows = (
        await db.execute(
            select(
                UserUsageActivity.conversation_id,
                UserUsageActivity.title,
                UserUsageActivity.prompt_preview,
                UserUsageActivity.created_at,
            )
            .where(
                UserUsageActivity.user_id == user.id,
                UserUsageActivity.source == _MINDMATE_REQUEST_TYPE,
                UserUsageActivity.conversation_id.in_(conversation_ids),
            )
            .order_by(UserUsageActivity.created_at.desc())
        )
    ).all()
    titles: dict[str, str] = {}
    for activity in activity_rows:
        conv_id = str(activity.conversation_id or "")
        if not conv_id or conv_id in titles:
            continue
        titles[conv_id] = conversation_fallback_title(activity.title, activity.prompt_preview)

    dify_user = mindmate_dify_user_id(user)
    payload: List[Dict[str, Any]] = []
    for row in rows:
        conv_id = str(row.conversation_id or "").strip()
        if not conv_id:
            continue
        payload.append(
            {
                "id": conv_id,
                "name": titles.get(conv_id, ""),
                "created_at": _unix_seconds(row.created_at),
                "updated_at": _unix_seconds(row.updated_at),
                "channel": "web",
                "dify_user": dify_user,
                "server": 1,
                "mindbot_config_id": None,
            }
        )
    return payload
