"""Browser jump endpoints for school-platform SSO."""

from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from services.auth.school_sso.registry import (
    get_school_sso_adapter,
    resolve_school_profile,
    school_adapter_ready,
)
from services.auth.school_sso.session import login_with_school_profile
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.auth import get_client_ip

logger = logging.getLogger(__name__)

router = APIRouter(tags=["School SSO"])

_FALLBACK = "/auth?school_sso=failed"


def _fail_redirect(reason: str) -> RedirectResponse:
    """Send the browser back to the login card with a failure flag."""
    return RedirectResponse(url=f"{_FALLBACK}&reason={quote(reason)}", status_code=303)


@router.get("/loginByXz")
async def login_by_xz(request: Request, token: Optional[str] = None):
    """
    小致 jump URL kept for existing Bayi school links.

    Decrypt and validation stay the same as the old Bayi host: AES with the
    小致 key, ``from=bayi``, timestamp within five minutes, then home.
    """
    return await school_sso_jump("loginByXz", request, token)


@router.get("/sso/{school}")
async def school_sso_jump(school: str, request: Request, token: Optional[str] = None):
    """
    School platform jump: ``/sso/{school}?token=...``.

    Bayi decrypts the 小致 payload. 雁南小学 exchanges the token at their
    user-info API. Success sets the normal session cookies plus a resume cookie.
    """
    adapter = get_school_sso_adapter(school)
    if adapter is None:
        return _fail_redirect("unknown_school")
    slug = adapter.slug
    if not school_adapter_ready(slug):
        logger.warning("School SSO jump for %s rejected: adapter not configured", slug)
        return _fail_redirect("not_ready")

    jump_token = (token or request.query_params.get("access_token") or "").strip()
    if not jump_token:
        return _fail_redirect("missing_token")

    client_ip = get_client_ip(request)
    try:
        profile = await resolve_school_profile(slug, jump_token, client_ip)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("School SSO adapter error school=%s: %s", slug, exc, exc_info=True)
        return _fail_redirect("adapter_error")
    if profile is None:
        return _fail_redirect("invalid_token")

    redirect = RedirectResponse(url="/", status_code=303)
    try:
        user = await login_with_school_profile(redirect, request, profile)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("School SSO login error school=%s: %s", slug, exc, exc_info=True)
        return _fail_redirect("login_error")
    if user is None:
        return _fail_redirect("provision_failed")
    return redirect
