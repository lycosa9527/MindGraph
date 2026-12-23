"""OAuth 2.1 authorization-code helpers: PKCE S256 and the authorize URL."""

from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import urlencode

from services.auth.school_sso.oauth_config import SchoolOAuthSettings

_CODE_VERIFIER_BYTES = 32


def mint_code_verifier() -> str:
    """RFC 7636 code verifier."""
    return secrets.token_urlsafe(_CODE_VERIFIER_BYTES)


def code_challenge_s256(verifier: str) -> str:
    """S256 code challenge, base64url without padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def oauth_redirect_uri(origin: str, slug: str) -> str:
    """Exact redirect URI registered with the school authorization server."""
    base = (origin or "").rstrip("/")
    return f"{base}/sso/{slug}/callback"


def build_authorize_url(
    settings: SchoolOAuthSettings,
    *,
    redirect_uri: str,
    state: str,
    code_verifier: str,
) -> str:
    """Authorization request: response_type=code, state, and PKCE S256."""
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.client_id,
            "redirect_uri": redirect_uri,
            "scope": settings.scope,
            "state": state,
            "code_challenge": code_challenge_s256(code_verifier),
            "code_challenge_method": "S256",
        }
    )
    separator = "&" if "?" in settings.authorize_url else "?"
    return f"{settings.authorize_url}{separator}{query}"
