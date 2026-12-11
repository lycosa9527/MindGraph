"""
User API token endpoints for OpenClaw (mgat_) — browser session mints token.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.domain.messages import Language, Messages
from models.domain.user_api_token import UserAPIToken
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from routers.auth.dependencies import get_language_dependency
from services.auth.user_api_token_issue import (
    issue_user_api_token,
    reveal_stored_user_api_token,
)
from services.redis.cache.redis_user_token_cache import user_token_cache
from utils.auth import (
    get_current_user,
    require_not_mgat_for_token_mint,
)
from utils.auth.datetime_compat import as_utc_aware
from utils.auth.school_tier import (
    TIER_FEATURE_API_TOKEN,
    assert_user_has_school_tier_feature,
    user_has_school_tier_feature,
)

router = APIRouter(tags=["Authentication"])


@router.post("/api-token", dependencies=[Depends(require_not_mgat_for_token_mint)])
async def create_user_api_token(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
) -> dict[str, Any]:
    """Create or replace the single user API token (mgat_). Session-JWT only."""
    await assert_user_has_school_tier_feature(
        db,
        current_user,
        TIER_FEATURE_API_TOKEN,
        lang,
    )
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "api_token_create",
        identifier,
        max_requests=10,
        window_seconds=3600,
    )
    issued = await issue_user_api_token(db, current_user)
    return {
        "token": issued.token,
        "expires_at": issued.expires_at.isoformat(),
        "account": issued.account,
    }


@router.get("/api-token")
async def get_user_api_token_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
) -> dict[str, Any]:
    """Return metadata and the raw token when ciphertext is stored."""
    if not await user_has_school_tier_feature(db, current_user, TIER_FEATURE_API_TOKEN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=Messages.error("school_tier_feature_unavailable", lang),
        )
    result = await db.execute(
        select(UserAPIToken).where(
            UserAPIToken.user_id == current_user.id,
            UserAPIToken.is_active.is_(True),
        )
    )
    row = result.scalar_one_or_none()
    if not row or as_utc_aware(row.expires_at) <= datetime.now(UTC):
        return {
            "exists": False,
            "token": None,
            "expires_at": None,
            "last_used_at": None,
            "created_at": None,
            "is_active": False,
        }
    return {
        "exists": True,
        "token": reveal_stored_user_api_token(row),
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "is_active": bool(row.is_active),
    }


@router.delete("/api-token")
async def revoke_user_api_token(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> dict[str, Any]:
    """Revoke the user's API token."""
    result = await db.execute(select(UserAPIToken).where(UserAPIToken.user_id == current_user.id))
    row = result.scalar_one_or_none()
    if not row:
        return {"ok": True, "revoked": False}
    token_hash = row.token_hash
    row.is_active = False
    row.token_ciphertext = None
    await db.commit()
    await user_token_cache.invalidate_by_token_hash_64(token_hash)
    return {"ok": True, "revoked": True}
