"""Start and finish an OAuth 2.0 authorization-code login for one school."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import RedirectResponse

from services.auth.school_sso.oauth_client import exchange_authorization_code, fetch_oauth_userinfo
from services.auth.school_sso.oauth_config import SchoolOAuthSettings
from services.auth.school_sso.oauth_pkce import build_authorize_url, mint_code_verifier, oauth_redirect_uri
from services.auth.school_sso.oauth_profile import profile_from_userinfo
from services.auth.school_sso.oauth_state import SchoolOAuthState, mint_school_oauth_state
from services.auth.school_sso.portal import school_sso_public_origin
from services.auth.school_sso.types import SchoolSsoProfile


async def start_school_oauth(settings: SchoolOAuthSettings, request: Request) -> RedirectResponse:
    """Redirect the browser to the school's authorize endpoint."""
    origin = school_sso_public_origin(str(request.base_url))
    redirect_uri = oauth_redirect_uri(origin, settings.slug)
    verifier = mint_code_verifier()
    state = await mint_school_oauth_state(settings, verifier, redirect_uri, request.query_params.get("redirect", "/"))
    url = build_authorize_url(
        settings,
        redirect_uri=redirect_uri,
        state=state,
        code_verifier=verifier,
    )
    return RedirectResponse(url=url, status_code=303)


async def complete_school_oauth(
    settings: SchoolOAuthSettings, code: str, stored: SchoolOAuthState
) -> SchoolSsoProfile | None:
    """Exchange the code and read the school userinfo profile."""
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
