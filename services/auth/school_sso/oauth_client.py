"""Exchange an authorization code and load the school userinfo document."""

from __future__ import annotations

import logging
from typing import Any

import httpx2

from services.auth.school_sso.oauth_config import SchoolOAuthSettings
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, JSON_PARSE_ERRORS

logger = logging.getLogger(__name__)

_HTTP_ERRORS = (httpx2.HTTPError, *BACKGROUND_INFRA_ERRORS)
_TIMEOUT = httpx2.Timeout(8.0, connect=5.0)


async def exchange_authorization_code(
    settings: SchoolOAuthSettings,
    *,
    code: str,
    redirect_uri: str,
    code_verifier: str,
) -> str | None:
    """POST the token endpoint and return the access token. The code is one-time."""
    body = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": settings.client_id,
        "client_secret": settings.client_secret,
        "code_verifier": code_verifier,
    }
    try:
        async with httpx2.AsyncClient(timeout=_TIMEOUT, follow_redirects=False) as client:
            response = await client.post(
                settings.token_url,
                data=body,
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
            payload = response.json()
    except _HTTP_ERRORS as exc:
        logger.warning("School OAuth token exchange failed school=%s: %s", settings.slug, exc)
        return None
    except JSON_PARSE_ERRORS as exc:
        logger.warning("School OAuth token JSON invalid school=%s: %s", settings.slug, exc)
        return None
    if not isinstance(payload, dict):
        return None
    token = str(payload.get("access_token") or "").strip()
    return token or None


async def fetch_oauth_userinfo(settings: SchoolOAuthSettings, access_token: str) -> Any | None:
    """GET the userinfo endpoint with the access token."""
    try:
        async with httpx2.AsyncClient(timeout=_TIMEOUT, follow_redirects=False) as client:
            response = await client.get(
                settings.userinfo_url,
                headers={"Accept": "application/json", "Authorization": f"Bearer {access_token}"},
            )
            response.raise_for_status()
            return response.json()
    except _HTTP_ERRORS as exc:
        logger.warning("School OAuth userinfo failed school=%s: %s", settings.slug, exc)
        return None
    except JSON_PARSE_ERRORS as exc:
        logger.warning("School OAuth userinfo JSON invalid school=%s: %s", settings.slug, exc)
        return None
