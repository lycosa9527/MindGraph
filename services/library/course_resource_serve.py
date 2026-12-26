"""Serve unpacked course files on the dedicated course host.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import re
from pathlib import PurePosixPath

from fastapi import Request
from fastapi.responses import RedirectResponse, Response

from config.settings import config
from models.domain.library_course_resources import LibraryCourseResource
from services.library.course_resource_handoff import (
    COURSE_COOKIE_NAME,
    COURSE_SESSION_TTL_SECONDS,
    consume_course_handoff_ticket,
    course_session_payload,
    mint_course_session,
)
from services.library.course_resource_login_gate import (
    course_login_gate_response,
    course_share_denied_response,
)
from services.library.course_resource_pack import (
    ALLOWED_COURSE_SUFFIXES,
    mime_type_for_course_path,
)
from services.library.course_resource_share_access import (
    admit_course_viewer,
    inspect_course_share,
    load_course_resource_by_token,
)
from services.library.course_resource_storage import read_course_file
from services.redis.rate_limiting.redis_rate_limiter import RedisRateLimiter
from utils.auth.course_resource_host import (
    app_public_origin,
    course_enter_caller_allowed,
    sanitize_return_origin,
)
from utils.auth.request_helpers import get_client_ip, is_https

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,48}$")
_HEALTH_PATHS = frozenset({"/health", "/healthz", "/ready"})


def clean_course_share_token(raw: str) -> str | None:
    """Return a share token, or None when the value is not usable."""
    token = (raw or "").strip()
    if not _TOKEN_RE.fullmatch(token):
        return None
    return token


def clean_course_relative_path(raw: str, entry_path: str) -> str | None:
    """Return a stored relative path, or None when the request path is unsafe."""
    text = (raw or "").strip().lstrip("/")
    if not text or text.endswith("/"):
        return entry_path or "index.html"
    if "\\" in text or "\x00" in text:
        return None
    parts = text.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return None
    return text


def app_open_url(token: str, return_origin: str) -> str:
    """Absolute app-host URL that restarts the login handoff."""
    origin = sanitize_return_origin(return_origin) or app_public_origin()
    return f"{origin}/c/{token}"


def course_host_passthrough_path(path: str) -> bool:
    """True when the course host should leave the request to the main app."""
    return path in _HEALTH_PATHS


async def _resource_by_token(token: str) -> LibraryCourseResource | None:
    """Load a course resource by share token, raising when the lookup fails."""
    return await load_course_resource_by_token(token)


async def handle_course_host_request(request: Request) -> Response:
    """Handle every request that arrives on the course-site host."""
    if not config.FEATURE_AI_COURSE_RESOURCE:
        return Response(status_code=404, content=b"Not found")
    allowed, _, _ = await RedisRateLimiter().check_and_record(
        category="api_course_resource_host",
        identifier=f"ip:{get_client_ip(request)}",
        max_attempts=240,
        window_seconds=60,
    )
    if not allowed:
        return Response(status_code=429, content=b"Too many requests")
    path = request.url.path or "/"
    if path == "/enter":
        if request.method != "POST":
            return Response(status_code=405, content=b"Method not allowed")
        return await _enter(request)
    parts = [part for part in path.split("/") if part]
    if not parts:
        return Response(status_code=404, content=b"Not found")
    token = clean_course_share_token(parts[0])
    if token is None:
        return Response(status_code=404, content=b"Not found")
    relative = "/".join(parts[1:])
    return await _serve(request, token, relative)


async def _enter(request: Request) -> Response:
    if not course_enter_caller_allowed(
        origin=request.headers.get("origin") or "",
        referer=request.headers.get("referer") or "",
    ):
        return Response(status_code=403, content=b"Course ticket is invalid")
    form = await request.form()
    ticket = str(form.get("ticket") or "").strip()
    token = clean_course_share_token(str(form.get("token") or ""))
    if token is None:
        return Response(status_code=404, content=b"Not found")
    payload = await consume_course_handoff_ticket(ticket)
    if payload is None or payload.get("share_token") != token:
        return Response(status_code=403, content=b"Course ticket is invalid")
    try:
        row = await _resource_by_token(token)
    except RuntimeError as exc:
        logger.error("[CourseResource] token lookup failed: %s", exc)
        return Response(status_code=503, content=b"Course share unavailable")
    if row is None:
        return Response(status_code=404, content=b"Not found")
    try:
        denied = await inspect_course_share(row.id, int(payload["user_id"]))
    except (RuntimeError, KeyError, TypeError, ValueError) as exc:
        logger.error("[CourseResource] share inspect failed: %s", exc)
        return Response(status_code=503, content=b"Course share unavailable")
    if denied:
        return course_share_denied_response(request, denied)
    try:
        session_id = await mint_course_session(
            int(payload["user_id"]),
            return_origin=str(payload.get("return_origin") or ""),
            share_token=token,
        )
    except RuntimeError as exc:
        logger.error("[CourseResource] session mint failed: %s", exc)
        return Response(status_code=503, content=b"Course session unavailable")
    response = RedirectResponse(
        url=f"/{token}/",
        status_code=303,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Referrer-Policy": "no-referrer",
        },
    )
    response.set_cookie(
        key=COURSE_COOKIE_NAME,
        value=session_id,
        httponly=True,
        secure=is_https(request),
        samesite="lax",
        path="/",
        max_age=COURSE_SESSION_TTL_SECONDS,
    )
    return response


async def _serve(request: Request, token: str, relative: str) -> Response:
    session = await course_session_payload(request.cookies.get(COURSE_COOKIE_NAME) or "")
    if session is None or str(session.get("share_token") or "") != token:
        if not relative:
            return course_login_gate_response(token, request)
        origin = "" if session is None else str(session.get("return_origin") or "")
        return RedirectResponse(url=app_open_url(token, origin), status_code=303)
    try:
        row = await _resource_by_token(token)
    except RuntimeError as exc:
        logger.error("[CourseResource] token lookup failed: %s", exc)
        return Response(status_code=503, content=b"Course share unavailable")
    if row is None:
        return Response(status_code=404, content=b"Not found")
    try:
        denied = await admit_course_viewer(row.id, int(session["user_id"]))
    except (RuntimeError, KeyError, TypeError, ValueError) as exc:
        logger.error("[CourseResource] share admit failed: %s", exc)
        return Response(status_code=503, content=b"Course share unavailable")
    if denied:
        if not relative:
            return course_share_denied_response(request, denied)
        origin = str(session.get("return_origin") or "")
        return RedirectResponse(url=app_open_url(token, origin), status_code=303)
    path = clean_course_relative_path(relative, row.entry_path)
    if path is None:
        return Response(status_code=404, content=b"Not found")
    if PurePosixPath(path).suffix.lower() not in ALLOWED_COURSE_SUFFIXES:
        return Response(status_code=404, content=b"Not found")
    try:
        data = await read_course_file(row.cos_prefix, path)
    except (RuntimeError, OSError, ValueError) as exc:
        logger.error("[CourseResource] site read failed id=%s: %s", row.id, exc)
        return Response(status_code=503, content=b"Course site unavailable", headers={"Cache-Control": "no-store"})
    if data is None:
        return Response(status_code=404, content=b"Not found")
    return Response(
        content=data,
        media_type=mime_type_for_course_path(path),
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


def course_site_content_security_policy() -> str:
    """CSP for uploaded course HTML on the isolated course host."""
    return (
        "default-src 'self' data: blob: https:; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval' blob: https:; "
        "style-src 'self' 'unsafe-inline' https:; "
        "img-src 'self' data: blob: https:; "
        "font-src 'self' data: https:; "
        "connect-src 'self' data: blob: https:; "
        "media-src 'self' blob: https:; "
        "worker-src 'self' blob:; "
        "frame-src 'self' blob: https:; "
        "frame-ancestors 'none'; "
        "base-uri 'self';"
    )
