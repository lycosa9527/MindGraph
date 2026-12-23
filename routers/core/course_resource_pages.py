"""App-host share links for AI course resources.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from config.settings import config
from models.domain.auth import User
from models.domain.library_course_resources import LibraryCourseResource
from routers.auth.dependencies import get_current_user_optional
from services.library.course_resource_handoff import mint_course_handoff_ticket
from utils.auth.course_resource_host import (
    course_resource_origin,
    is_course_resource_host_header,
)
from utils.auth.request_helpers import is_https
from utils.db.session_open import system_rls_session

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
        async with system_rls_session() as db:
            return await db.scalar(select(LibraryCourseResource).where(LibraryCourseResource.share_token == token))
    except SQLAlchemyError as exc:
        logger.error("[CourseResource] token lookup failed: %s", exc)
        raise HTTPException(status_code=500, detail="Course resource lookup failed") from exc


@router.get("/c/{token}")
async def open_course_resource_link(
    token: str,
    request: Request,
    current_user: User | None = Depends(get_current_user_optional),
) -> RedirectResponse:
    """Send a signed-in viewer from the app host to the course host."""
    if not config.FEATURE_AI_COURSE_RESOURCE:
        raise HTTPException(status_code=404, detail="Feature is disabled")
    if is_course_resource_host_header(request.headers.get("host") or ""):
        raise HTTPException(status_code=404, detail="Not found")
    cleaned = _clean_token(token)
    if current_user is None:
        return RedirectResponse(
            url=f"/auth?redirect={quote(f'/c/{cleaned}', safe='')}",
            status_code=303,
        )
    row = await resource_by_share_token(cleaned)
    if row is None:
        raise HTTPException(status_code=404, detail="Course resource not found")
    host = (request.headers.get("host") or "").strip()
    scheme = "https" if is_https(request) else "http"
    return_origin = f"{scheme}://{host}" if host else ""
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
    target = f"{origin}/enter?ticket={quote(ticket, safe='')}&token={quote(cleaned, safe='')}"
    return RedirectResponse(url=target, status_code=303, headers={"Referrer-Policy": "no-referrer"})
