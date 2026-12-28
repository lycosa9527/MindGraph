"""
Validation for user-scoped API tokens (mgat_ prefix).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select

from models.domain.auth import User
from models.domain.messages import Language, Messages, get_request_language
from models.domain.user_api_token import UserAPIToken
from services.redis.cache.redis_user_token_cache import user_token_cache
from services.utils.error_types import DATABASE_ERRORS

try:
    from services.redis.cache.redis_org_cache import org_cache
    from services.redis.cache.redis_user_cache import user_cache
except ImportError:
    org_cache = None
    user_cache = None

from utils.auth.bayi_mode import same_account_key
from utils.auth.connection_types import HttpOrWebSocket
from utils.auth.mg_client import bind_mg_client_from_connection, mg_client_display_label
from utils.auth.org_sso_lock import load_user_org, raise_if_org_sso_locked, sso_lock_allows_path
from utils.auth.org_subscription import enforce_org_accessible_or_raise
from utils.auth.request_helpers import get_client_ip
from utils.auth.school_tier import TIER_FEATURE_API_TOKEN, user_has_school_tier_feature
from utils.db.session_open import system_rls_session, user_rls_session

logger = logging.getLogger(__name__)

_redis = SimpleNamespace(available=False, user_cache=None, org_cache=None)

if user_cache is not None:
    _redis.available = True
    _redis.user_cache = user_cache
    _redis.org_cache = org_cache


async def _load_user(user_id: int) -> Optional[User]:
    """Load user."""
    if _redis.available and _redis.user_cache:
        user = await _redis.user_cache.get_by_id(int(user_id))
        if user:
            return user
    async with user_rls_session(int(user_id)) as db:
        result = await db.execute(select(User).where(User.id == int(user_id)))
        row = result.scalar_one_or_none()
        if row and _redis.available and _redis.user_cache:
            await _redis.user_cache.cache_user_if_absent(row)
        return row


async def _check_org_access_async(
    user: User,
    request: Optional[HttpOrWebSocket] = None,
) -> None:
    """Check org access async."""
    if not user.organization_id:
        return
    org_row = None
    if _redis.available and _redis.org_cache:
        org_row = await _redis.org_cache.get_by_id(user.organization_id)
        if org_row:
            await enforce_org_accessible_or_raise(org_row, "en", user)
    path = _connection_path(request) if request is not None else ""
    if path.startswith("/api/") and sso_lock_allows_path(path):
        return
    if org_row is None:
        org_row = await load_user_org(user)
    lang: Language = "en"
    if request is not None:
        lang = get_request_language(
            request.headers.get("X-Language"),
            request.headers.get("Accept-Language", ""),
        )
    await raise_if_org_sso_locked(user, org_row, lang)


def _connection_path(connection: HttpOrWebSocket) -> str:
    """HTTP path or WebSocket path for TokenAudit."""
    url = getattr(connection, "url", None)
    if url is not None and getattr(url, "path", None):
        return str(url.path)
    scope = getattr(connection, "scope", None)
    if isinstance(scope, dict):
        path = scope.get("path")
        if isinstance(path, str) and path:
            return path
    return ""


def _log_mgat_audit(connection: Optional[HttpOrWebSocket], user_id: int) -> None:
    """Bind client label and emit TokenAudit line for mgat_ validation."""
    if connection is None:
        return
    if getattr(connection.state, "_mgat_audit_logged", False):
        return
    setattr(connection.state, "_mgat_audit_logged", True)
    client = bind_mg_client_from_connection(connection)
    ip = get_client_ip(connection)
    path = _connection_path(connection)
    logger.info(
        "[TokenAudit] mgat validated: user=%s, ip=%s, client=%s (%s), path=%s",
        user_id,
        ip,
        client,
        mg_client_display_label(client),
        path,
    )


async def validate_user_token(
    token: str,
    account_number: str,
    request: Optional[HttpOrWebSocket] = None,
) -> User:
    """
    Validate mgat_ token + account phone binding.

    Raises HTTPException on any failure (generic 401 for auth failures).
    """
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    account_number = (account_number or "").strip()
    if not account_number:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="X-MG-Account header required with API token",
        )

    token_hash_full = hashlib.sha256(token.encode("utf-8")).hexdigest()
    user_id: Optional[int] = None
    record: Optional[UserAPIToken] = None

    cached = await user_token_cache.get_by_raw_token(token)
    if cached:
        if user_token_cache.is_expired(cached) or not cached.get("is_active", True):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
        user_id = int(cached["user_id"])
    else:
        async with system_rls_session() as db:
            result = await db.execute(
                select(UserAPIToken).where(
                    UserAPIToken.token_hash == token_hash_full,
                    UserAPIToken.is_active.is_(True),
                    UserAPIToken.expires_at > datetime.now(UTC),
                )
            )
            record = result.scalar_one_or_none()
            if not record:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
            user_id = record.user_id
            record.last_used_at = datetime.now(UTC)
            try:
                await db.commit()
            except DATABASE_ERRORS:
                await db.rollback()
                logger.debug("[UserToken] last_used_at update failed", exc_info=True)
            else:
                await user_token_cache.set_from_row(token, record)

    user = await _load_user(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    if not same_account_key(user.phone, account_number):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    await _check_org_access_async(user, request)
    async with user_rls_session(int(user.id), getattr(user, "organization_id", None)) as db:
        allowed = await user_has_school_tier_feature(db, user, TIER_FEATURE_API_TOKEN)
    if not allowed:
        lang = "zh"
        if request is not None:
            lang = get_request_language(
                request.headers.get("X-Language"),
                request.headers.get("Accept-Language", ""),
            )
        error_msg = Messages.error("school_tier_feature_unavailable", lang)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=error_msg)
    _log_mgat_audit(request, user.id)
    return user
