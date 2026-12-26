"""App-host share links for AI course resources.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from config.settings import config
from models.domain.auth import User
from models.domain.library_course_resources import LibraryCourseResource
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from routers.auth.dependencies import get_current_user_optional
from services.library.course_resource_handoff import mint_course_handoff_ticket
from services.library.course_resource_login_gate import (
    course_handoff_form_response,
    course_login_gate_response,
    course_share_denied_response,
)
from services.library.course_resource_share_access import (
    inspect_course_share,
    load_course_resource_by_token,
)
from utils.auth.course_resource_host import (
    allowed_app_origin,
    app_public_origin,
    course_resource_origin,
    is_course_resource_host_header,
)
from utils.auth.request_helpers import is_https

logger = logging.getLogger(__name__)

router = APIRouter(tags=["course-resource-pages"])

_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,48}$")


def _clean_token(raw: str) -> str:
    token = (raw or "").strip()
    if not _TOKEN_RE.fullmatch(token):
        raise HTTPException(status_code=404, detail="Course resource not found")
    return token


async def resource_by_share_token(token: str) -> LibraryCourseResource | None:
    """Load a course resource by share token under system RLS."""
    try:
        return await load_course_resource_by_token(token)
    except RuntimeError as exc:
        logger.error("[CourseResource] token lookup failed: %s", exc)
        raise HTTPException(status_code=503, detail="Course resource lookup failed") from exc


@router.get("/c/{token}")
async def open_course_resource_link(
    token: str,
    request: Request,
    current_user: User | None = Depends(get_current_user_optional),
) -> Response:
    """Send a signed-in viewer from the app host to the course host."""
    if not config.FEATURE_AI_COURSE_RESOURCE:
        raise HTTPException(status_code=404, detail="Feature is disabled")
    if is_course_resource_host_header(request.headers.get("host") or ""):
        raise HTTPException(status_code=404, detail="Not found")
    cleaned = _clean_token(token)
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "course_resource_open",
        identifier,
        max_requests=60,
        window_seconds=60,
    )
    if current_user is None:
        return course_login_gate_response(cleaned, request)
    row = await resource_by_share_token(cleaned)
    if row is None:
        raise HTTPException(status_code=404, detail="Course resource not found")
    try:
        denied = await inspect_course_share(row.id, current_user.id)
    except RuntimeError as exc:
        logger.error("[CourseResource] share inspect failed: %s", exc)
        raise HTTPException(status_code=503, detail="Course share unavailable") from exc
    if denied:
        return course_share_denied_response(request, denied)
    host = (request.headers.get("host") or "").strip()
    scheme = "https" if is_https(request) else "http"
    return_origin = allowed_app_origin(scheme, host) or app_public_origin()
    try:
        ticket = await mint_course_handoff_ticket(
            user_id=current_user.id,
            share_token=cleaned,
            return_origin=return_origin,
        )
    except RuntimeError as exc:
        logger.error("[CourseResource] handoff mint failed: %s", exc)
        raise HTTPException(status_code=503, detail="Course handoff unavailable") from exc
    origin = course_resource_origin(https=is_https(request), port=request.url.port)
    return course_handoff_form_response(
        request,
        action=f"{origin}/enter",
        ticket=ticket,
        token=cleaned,
    )
