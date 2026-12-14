"""
API Key Management for MindGraph
Author: lycosa9527
Made by: MindSpring Team

Functions for managing API keys for external integrations.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import secrets
from datetime import UTC, datetime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import APIKey
from services.utils.error_types import DATABASE_ERRORS

logger = logging.getLogger(__name__)


async def consume_api_key_request(api_key: str, db: AsyncSession) -> tuple[int, str] | None:
    """Authorize and count once under the same PostgreSQL row lock.

    Under READ COMMITTED, a concurrent UPDATE rechecks its predicate after
    waiting for the other transaction. Never replay an ambiguous commit.
    """
    now = func.timezone("UTC", func.statement_timestamp())
    active = (APIKey.key == api_key, APIKey.is_active.is_(True))
    expired = APIKey.expires_at <= now
    try:
        row = (
            await db.execute(
                update(APIKey)
                .where(
                    *active,
                    or_(APIKey.expires_at.is_(None), APIKey.expires_at > now),
                    or_(APIKey.quota_limit.is_(None), APIKey.quota_limit == 0, APIKey.usage_count < APIKey.quota_limit),
                )
                .values(usage_count=APIKey.usage_count + 1, last_used_at=now)
                .returning(APIKey.id, APIKey.name)
                .execution_options(synchronize_session=False)
            )
        ).one_or_none()
        if row is not None:
            await db.commit()
            return row.id, row.name

        # The rare denial path preserves existing expired/quota responses.
        reason = (await db.execute(select(expired.label("expired"), APIKey.quota_limit).where(*active))).one_or_none()
        await db.rollback()
    except DATABASE_ERRORS:
        await db.rollback()
        raise
    if reason is None:
        return None
    if reason.expired:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key has expired")
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"API key quota exceeded. Limit: {reason.quota_limit}",
    )


async def generate_api_key(
    name: str, description: str, quota_limit: Optional[int], db: AsyncSession, *, expires_at: datetime | None = None
) -> str:
    """
    Generate a new API key.

    Args:
        name: Name for the key (e.g., "Dify Integration")
        description: Description of the key's purpose
        quota_limit: Maximum number of requests (None = unlimited)
        db: Async database session
        expires_at: Optional UTC expiration written with the initial insert

    Returns:
        Generated API key string (mg_...)
    """
    key = f"mg_{secrets.token_urlsafe(32)}"

    api_key_record = APIKey(
        key=key,
        name=name,
        description=description,
        quota_limit=quota_limit,
        usage_count=0,
        is_active=True,
        created_at=datetime.now(UTC),
        expires_at=expires_at,
    )

    db.add(api_key_record)
    try:
        await db.commit()
    except DATABASE_ERRORS:
        await db.rollback()
        raise

    quota_info = quota_limit or "unlimited"
    logger.info("Generated API key: %s (quota: %s)", name, quota_info)

    return key
