"""Block product API use while a school SSO lock is on.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from fastapi import Request
from starlette.responses import JSONResponse, RedirectResponse, Response

from models.domain.messages import Language, get_request_language
from utils.auth.auth_resolution import AUTH_CONTEXT_USER_ATTR
from utils.auth.org_sso_lock import (
    load_user_org,
    org_sso_locked_detail,
    sso_lock_allows_path,
    user_blocked_by_org_sso_lock,
)


def _request_language(request: Request) -> Language:
    """Language for the lock 403 body."""
    return get_request_language(
        request.headers.get("X-Language"),
        request.headers.get("Accept-Language"),
    )


async def school_sso_lock_middleware(request: Request, call_next) -> Response:
    """Keep login and /me open; reject other product use for locked schools."""
    if request.method == "OPTIONS":
        return await call_next(request)
    user = getattr(request.state, AUTH_CONTEXT_USER_ATTR, None)
    if user is None:
        return await call_next(request)
    path = request.url.path
    if sso_lock_allows_path(path):
        return await call_next(request)
    org = await load_user_org(user)
    if not user_blocked_by_org_sso_lock(user, org):
        return await call_next(request)
    if path.startswith("/api/"):
        return JSONResponse(
            status_code=403,
            content={"detail": org_sso_locked_detail(_request_language(request))},
        )
    return RedirectResponse(url="/", status_code=303)
