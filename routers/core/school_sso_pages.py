"""Browser jump endpoints for school-platform SSO."""

from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from services.auth.school_sso.oauth_flow import complete_school_oauth, start_school_oauth
from services.auth.school_sso.org_config import (
    resolve_school_oauth_settings,
    school_oauth_login_ready,
)
from services.auth.school_sso.registry import (
    get_school_sso_adapter,
    resolve_school_profile,
    school_adapter_ready,
)
from services.auth.school_sso.session import login_with_school_profile
from services.auth.school_sso.types import SchoolSsoProfile
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.auth import get_client_ip

logger = logging.getLogger(__name__)

router = APIRouter(tags=["School SSO"])

_FALLBACK = "/auth?school_sso=failed"


def _fail_redirect(reason: str) -> RedirectResponse:
    """Send the browser back to the login card with a failure flag."""
    return RedirectResponse(url=f"{_FALLBACK}&reason={quote(reason)}", status_code=303)


async def _finish_login(request: Request, profile: SchoolSsoProfile) -> RedirectResponse:
    """Open a MindGraph session and send the browser home."""
    redirect = RedirectResponse(url="/", status_code=303)
    try:
        user = await login_with_school_profile(redirect, request, profile)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("School SSO login error school=%s: %s", profile.school, exc, exc_info=True)
        return _fail_redirect("login_error")
    if user is None:
        return _fail_redirect("provision_failed")
    return redirect


@router.get("/loginByXz")
async def login_by_xz(request: Request, token: Optional[str] = None):
    """
    小致 jump URL kept for existing Bayi school links.

    Decrypt and validation stay the same as the old Bayi host: AES with the
    小致 key, ``from=bayi``, timestamp within five minutes, then home.
    """
    return await school_sso_jump("loginByXz", request, token)


@router.get("/sso/{school}/callback")
async def school_sso_oauth_callback(
    school: str,
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
):
    """OAuth 2.0 redirect URI: exchange the authorization code, then sign in."""
    adapter = get_school_sso_adapter(school)
    slug = adapter.slug if adapter is not None else (school or "").strip().lower()
    oauth_school = adapter.oauth_start if adapter is not None else False
    if not oauth_school:
        settings = await resolve_school_oauth_settings(slug)
        oauth_school = settings is not None
    if not oauth_school:
        return _fail_redirect("unknown_school")
    if not await school_oauth_login_ready(slug):
        logger.warning("School OAuth callback for %s rejected: client not configured", slug)
        return _fail_redirect("not_ready")
    if (error or "").strip():
        logger.warning("School OAuth callback denied school=%s error=%s", slug, error)
        return _fail_redirect("oauth_denied")
    auth_code = (code or "").strip()
    auth_state = (state or "").strip()
    if not auth_code or not auth_state:
        return _fail_redirect("missing_code")
    try:
        profile = await complete_school_oauth(slug, auth_code, auth_state)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("School OAuth callback error school=%s: %s", slug, exc, exc_info=True)
        return _fail_redirect("adapter_error")
    if profile is None:
        return _fail_redirect("invalid_token")
    return await _finish_login(request, profile)


@router.get("/sso/{school}")
async def school_sso_jump(school: str, request: Request, token: Optional[str] = None):
    """
    School platform entry.

    Bayi decrypts the 小致 payload from ``?token=``. Other schools start
    OAuth 2.0 authorization code with PKCE. Success sets the normal session
    cookies plus a resume cookie.
    """
    adapter = get_school_sso_adapter(school)
    slug = adapter.slug if adapter is not None else (school or "").strip().lower()
    oauth_school = adapter.oauth_start if adapter is not None else False
    if adapter is None:
        settings = await resolve_school_oauth_settings(slug)
        oauth_school = settings is not None
        if not oauth_school:
            return _fail_redirect("unknown_school")
    if oauth_school:
        if not await school_oauth_login_ready(slug):
            logger.warning("School SSO jump for %s rejected: client not configured", slug)
            return _fail_redirect("not_ready")
        try:
            started = await start_school_oauth(slug, request)
        except BACKGROUND_INFRA_ERRORS as exc:
            logger.error("School OAuth start error school=%s: %s", slug, exc, exc_info=True)
            return _fail_redirect("adapter_error")
        if started is None:
            return _fail_redirect("adapter_error")
        return started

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
    return await _finish_login(request, profile)
