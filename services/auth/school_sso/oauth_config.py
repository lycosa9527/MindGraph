"""Per-school OAuth 2.0 client settings. The school is the authorization server."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class SchoolOAuthSettings:
    """Confidential client registration for one school IdP."""

    slug: str
    client_id: str
    client_secret: str
    authorize_url: str
    token_url: str
    userinfo_url: str
    scope: str
    org_code: str
    org_name: str
    org_id: int | None = None


def _oauth_endpoint_url(raw: str) -> str:
    """Return an HTTPS URL, or loopback HTTP used by a local fake IdP."""
    text = (raw or "").strip()
    parsed = urlparse(text)
    if not parsed.netloc:
        return ""
    if parsed.scheme == "https":
        return text
    if parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}:
        return text
    return ""


def _usable_secret(raw: str) -> bool:
    """Reject empty values and leftover CHANGE-ME placeholders."""
    text = (raw or "").strip()
    return bool(text) and "CHANGE-ME" not in text.upper()


def oauth_settings_ready(settings: SchoolOAuthSettings) -> bool:
    """True when this school has a complete authorization-code client registration."""
    if not _usable_secret(settings.client_id) or not _usable_secret(settings.client_secret):
        return False
    return bool(
        _oauth_endpoint_url(settings.authorize_url)
        and _oauth_endpoint_url(settings.token_url)
        and _oauth_endpoint_url(settings.userinfo_url)
    )
