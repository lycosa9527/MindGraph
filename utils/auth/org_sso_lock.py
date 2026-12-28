"""School SSO usage lock: login stays open, product use is blocked.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging

from fastapi import HTTPException, status

from models.domain.auth import Organization
from models.domain.messages import Language, Messages, get_request_language
from services.redis.cache.redis_org_cache import org_cache
from services.utils.error_types import DATABASE_ERRORS, REDIS_ERRORS
from utils.auth.roles import is_platform_level
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

ORG_SSO_LOCKED_CODE = "organization_sso_locked"

_BOOTSTRAP_PATHS = frozenset(
    {
        "/api/auth/me",
        "/api/auth/logout",
        "/api/auth/refresh",
        "/api/auth/session-status",
        "/api/auth/school-sso/resume",
    }
)


def is_org_sso_locked(org: object | None) -> bool:
    """True when the school SSO usage lock is on."""
    return bool(getattr(org, "sso_locked", False))


def should_bypass_org_sso_lock(user: object | None) -> bool:
    """Platform-tier actors may still use a locked school."""
    if user is None:
        return False
    return is_platform_level(user)


def org_sso_locked_detail(lang: Language) -> dict[str, str]:
    """Structured 403 body so the frontend can keep the lock overlay."""
    return {
        "code": ORG_SSO_LOCKED_CODE,
        "message": Messages.error("organization_sso_locked", lang=lang),
    }


def is_org_sso_locked_http_exception(exc: HTTPException) -> bool:
    """True when this HTTP error is the school SSO usage lock."""
    detail = exc.detail
    return isinstance(detail, dict) and detail.get("code") == ORG_SSO_LOCKED_CODE


def sso_lock_allows_path(path: str) -> bool:
    """Session bootstrap, logout, and non-API documents stay reachable."""
    raw = (path or "").split("?", 1)[0].strip()
    if not raw:
        return False
    cleaned = raw.rstrip("/") or "/"
    if cleaned in _BOOTSTRAP_PATHS:
        return True
    if cleaned.startswith("/api/"):
        return False
    if cleaned == "/c" or cleaned.startswith("/c/"):
        return False
    return True


def user_blocked_by_org_sso_lock(user: object | None, org: object | None) -> bool:
    """True when this signed-in member must see the lock overlay."""
    if user is None or should_bypass_org_sso_lock(user):
        return False
    return is_org_sso_locked(org)


async def load_user_org(user: object) -> object | None:
    """Organization row for a signed-in user, or None."""
    org_id = getattr(user, "organization_id", None)
    if not org_id:
        return None
    try:
        cached = await org_cache.get_by_id(int(org_id))
        if cached is not None:
            return cached
    except REDIS_ERRORS as exc:
        logger.warning("School SSO lock org cache lookup failed: %s", exc)
    try:
        async with system_rls_session() as db:
            return await db.get(Organization, int(org_id))
    except DATABASE_ERRORS as exc:
        logger.warning("School SSO lock org database lookup failed: %s", exc)
        return None


async def raise_if_org_sso_locked(user: object, org: object | None, lang: Language) -> None:
    """Raise 403 when a school member hits a blocked path while locked."""
    if not user_blocked_by_org_sso_lock(user, org):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=org_sso_locked_detail(lang),
    )


async def raise_if_user_org_sso_locked(user: object, lang: Language = "en") -> None:
    """Raise 403 when this member's school is SSO-locked."""
    org = await load_user_org(user)
    await raise_if_org_sso_locked(user, org, lang)


async def raise_if_request_org_sso_locked(
    user: object,
    request: object,
    lang: Language | None = None,
) -> None:
    """Raise 403 on product requests while the school SSO lock is on."""
    path = ""
    url = getattr(request, "url", None)
    if url is not None and getattr(url, "path", None):
        path = str(url.path)
    if sso_lock_allows_path(path):
        return
    resolved = lang
    if resolved is None:
        headers = getattr(request, "headers", None)
        resolved = get_request_language(
            headers.get("X-Language") if headers is not None else None,
            headers.get("Accept-Language") if headers is not None else None,
        )
    await raise_if_user_org_sso_locked(user, resolved)
