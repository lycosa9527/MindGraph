"""Start and finish an OAuth 2.1 authorization-code login for one school."""

from __future__ import annotations

import logging

from fastapi import Request
from fastapi.responses import RedirectResponse

from services.auth.school_sso.oauth_client import exchange_authorization_code, fetch_oauth_userinfo
from services.auth.school_sso.oauth_config import oauth_settings_ready
from services.auth.school_sso.org_config import resolve_school_oauth_settings
from services.auth.school_sso.oauth_pkce import build_authorize_url, mint_code_verifier, oauth_redirect_uri
from services.auth.school_sso.oauth_profile import profile_from_userinfo
from services.auth.school_sso.oauth_state import consume_school_oauth_state, mint_school_oauth_state
from services.auth.school_sso.portal import school_sso_public_origin
from services.auth.school_sso.types import SchoolSsoProfile
from services.utils.error_types import BACKGROUND_INFRA_ERRORS

logger = logging.getLogger(__name__)


async def start_school_oauth(slug: str, request: Request) -> RedirectResponse | None:
    """Redirect the browser to the school's authorize endpoint."""
    settings = await resolve_school_oauth_settings(slug)
    if settings is None or not oauth_settings_ready(settings):
        return None
    origin = school_sso_public_origin(str(request.base_url))
    redirect_uri = oauth_redirect_uri(origin, settings.slug)
    verifier = mint_code_verifier()
    try:
        state = await mint_school_oauth_state(settings.slug, verifier, redirect_uri)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("School OAuth start failed school=%s: %s", settings.slug, exc)
        return None
    url = build_authorize_url(
        settings,
        redirect_uri=redirect_uri,
        state=state,
        code_verifier=verifier,
    )
    return RedirectResponse(url=url, status_code=303)


async def complete_school_oauth(slug: str, code: str, state: str) -> SchoolSsoProfile | None:
    """Consume state, exchange the code, and read the school userinfo profile."""
    settings = await resolve_school_oauth_settings(slug)
    if settings is None or not oauth_settings_ready(settings):
        return None
    stored = await consume_school_oauth_state(state, settings.slug)
    if stored is None:
        logger.warning("School OAuth callback rejected school=%s: state missing", settings.slug)
        return None
    access_token = await exchange_authorization_code(
        settings,
        code=code,
        redirect_uri=stored.redirect_uri,
        code_verifier=stored.code_verifier,
    )
    if not access_token:
        return None
    document = await fetch_oauth_userinfo(settings, access_token)
    if document is None:
        return None
    return profile_from_userinfo(settings, document)
