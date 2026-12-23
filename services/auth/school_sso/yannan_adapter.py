"""雁南小学 adapter: OAuth 2.1 authorization code with PKCE."""

from __future__ import annotations

from models.domain.school_sso import SCHOOL_SSO_YANNAN
from services.auth.school_sso.oauth_config import oauth_settings_ready, school_oauth_settings
from services.auth.school_sso.types import SchoolSsoAdapter


def yannan_adapter_ready() -> bool:
    """True when the school's OAuth client registration is complete."""
    settings = school_oauth_settings(SCHOOL_SSO_YANNAN)
    return settings is not None and oauth_settings_ready(settings)


YANNAN_ADAPTER = SchoolSsoAdapter(
    slug=SCHOOL_SSO_YANNAN,
    name_key="auth.schoolSso.yannanName",
    pick_hint_key="auth.schoolSso.oauthHint",
    ready=yannan_adapter_ready,
    oauth_start=True,
)
