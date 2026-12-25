"""Browser jump endpoints for school-platform SSO."""

from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from services.auth.school_sso.oauth_config import oauth_settings_ready
from services.auth.school_sso.oauth_flow import complete_school_oauth, start_school_oauth
from services.auth.school_sso.oauth_state import consume_school_oauth_state
from services.auth.school_sso.org_config import resolve_school_oauth_settings
from services.auth.school_sso.registry import get_school_sso_adapter
from services.auth.school_sso.session import login_with_school_profile
from services.auth.school_sso.types import SchoolSsoProfile
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS
from utils.auth import get_client_ip

logger = logging.getLogger(__name__)

router = APIRouter(tags=["School SSO"])

_LOGIN_ERRORS = (*BACKGROUND_INFRA_ERRORS, *DATABASE_ERRORS)


def _fail_redirect(reason: str, return_path: str = "/") -> RedirectResponse:
    """Send the browser back to the login card with a failure flag."""
    params = {"school_sso": "failed", "reason": reason}
    if return_path != "/":
        params["redirect"] = return_path
    return RedirectResponse(url=f"/auth?{urlencode(params)}", status_code=303)


async def _finish_login(request: Request, profile: SchoolSsoProfile, return_path: str = "/") -> RedirectResponse:
    """Open a MindGraph session and return to the original local page."""
    redirect = RedirectResponse(url=return_path, status_code=303, headers={"Referrer-Policy": "no-referrer"})
    try:
        user = await login_with_school_profile(redirect, request, profile)
    except _LOGIN_ERRORS as exc:
        logger.error("School SSO login error school=%s: %s", profile.school, exc, exc_info=True)
        return _fail_redirect("login_error", return_path)
    if user is None:
        return _fail_redirect("provision_failed", return_path)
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
    settings = await resolve_school_oauth_settings(school)
    if settings is None:
        return _fail_redirect("unknown_school")
    if not oauth_settings_ready(settings):
        return _fail_redirect("not_ready")
    stored = await consume_school_oauth_state(state or "", settings)
    return_path = stored.return_path if stored else "/"
    if (error or "").strip():
        return _fail_redirect("oauth_denied", return_path)
    auth_code = (code or "").strip()
    if not auth_code or not (state or "").strip():
        return _fail_redirect("missing_code", return_path)
    if stored is None:
        return _fail_redirect("invalid_token")
    try:
        profile = await complete_school_oauth(settings, auth_code, stored)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("School OAuth callback error school=%s: %s", settings.slug, exc, exc_info=True)
        return _fail_redirect("adapter_error", return_path)
    if profile is None:
        return _fail_redirect("invalid_token", return_path)
    return await _finish_login(request, profile, return_path)


@router.get("/sso/{school}")
async def school_sso_jump(school: str, request: Request, token: Optional[str] = None):
    """
    School platform entry.

    Bayi decrypts the 小致 payload from ``?token=``. Other schools start
    OAuth 2.0 authorization code with PKCE. Success sets the normal session
    cookies plus a resume cookie.
    """
    adapter = get_school_sso_adapter(school)
    if adapter is None:
        settings = await resolve_school_oauth_settings(school)
        if settings is None:
            return _fail_redirect("unknown_school")
        if not oauth_settings_ready(settings):
            return _fail_redirect("not_ready")
        try:
            return await start_school_oauth(settings, request)
        except BACKGROUND_INFRA_ERRORS as exc:
            logger.error("School OAuth start error school=%s: %s", settings.slug, exc, exc_info=True)
            return _fail_redirect("adapter_error")

    if not adapter.ready():
        return _fail_redirect("not_ready")

    jump_token = (token or request.query_params.get("access_token") or "").strip()
    if not jump_token:
        return _fail_redirect("missing_token")

    client_ip = get_client_ip(request)
    try:
        profile = await adapter.resolve(jump_token, client_ip)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("School SSO adapter error school=%s: %s", adapter.slug, exc, exc_info=True)
        return _fail_redirect("adapter_error")
    if profile is None:
        return _fail_redirect("invalid_token")
    return await _finish_login(request, profile)
