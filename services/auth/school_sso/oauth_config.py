"""Per-school OAuth 2.0 client settings. The school is the authorization server."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

from models.domain.school_sso import SCHOOL_SSO_YANNAN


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


# slug -> (env prefix, default org code, default org name)
_OAUTH_SCHOOLS: dict[str, tuple[str, str, str]] = {
    SCHOOL_SSO_YANNAN: ("YANNAN", "YANNAN-001", "雁南小学"),
}


def _http_url(raw: str) -> str:
    """Return an absolute http(s) URL, or empty."""
    text = (raw or "").strip()
    parsed = urlparse(text)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return text
    return ""


def _env(name: str, default: str = "") -> str:
    """Read a stripped environment value."""
    return os.getenv(name, default).strip()


def _usable_secret(raw: str) -> bool:
    """Reject empty values and leftover CHANGE-ME placeholders."""
    text = (raw or "").strip()
    return bool(text) and "CHANGE-ME" not in text.upper()


def oauth_settings_ready(settings: SchoolOAuthSettings) -> bool:
    """True when this school has a complete authorization-code client registration."""
    if not _usable_secret(settings.client_id) or not _usable_secret(settings.client_secret):
        return False
    return bool(
        _http_url(settings.authorize_url) and _http_url(settings.token_url) and _http_url(settings.userinfo_url)
    )


def oauth_settings_from_env(
    slug: str,
    prefix: str,
    default_org_code: str,
    default_org_name: str,
) -> SchoolOAuthSettings:
    """Load one school's OAuth client from ``{PREFIX}_OAUTH_*`` env vars."""
    org_name = _env(f"{prefix}_ORG_DISPLAY_NAME", default_org_name) or default_org_name
    return SchoolOAuthSettings(
        slug=slug,
        client_id=_env(f"{prefix}_OAUTH_CLIENT_ID"),
        client_secret=_env(f"{prefix}_OAUTH_CLIENT_SECRET"),
        authorize_url=_http_url(_env(f"{prefix}_OAUTH_AUTHORIZE_URL")),
        token_url=_http_url(_env(f"{prefix}_OAUTH_TOKEN_URL")),
        userinfo_url=_http_url(_env(f"{prefix}_OAUTH_USERINFO_URL")),
        scope=_env(f"{prefix}_OAUTH_SCOPE", "openid profile") or "openid profile",
        org_code=_env(f"{prefix}_DEFAULT_ORG_CODE", default_org_code) or default_org_code,
        org_name=org_name,
    )


def oauth_school_slugs() -> tuple[str, ...]:
    """Registered OAuth school slugs, in declaration order."""
    return tuple(_OAUTH_SCHOOLS)


def oauth_env_prefix(slug: str) -> str | None:
    """Env prefix for one OAuth school, or None when the slug is unknown."""
    defaults = _OAUTH_SCHOOLS.get((slug or "").strip().lower())
    if defaults is None:
        return None
    return defaults[0]


def school_oauth_settings(slug: str) -> SchoolOAuthSettings | None:
    """Return OAuth settings for a school that uses authorization code login."""
    key = (slug or "").strip().lower()
    defaults = _OAUTH_SCHOOLS.get(key)
    if defaults is None:
        return None
    prefix, org_code, org_name = defaults
    return oauth_settings_from_env(key, prefix, org_code, org_name)
