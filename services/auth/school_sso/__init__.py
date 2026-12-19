"""School-platform SSO adapters and portal helpers."""

from services.auth.school_sso.cookie import (
    SCHOOL_SSO_COOKIE_NAME,
    clear_school_sso_cookie,
    read_school_sso_cookie,
)

__all__ = [
    "SCHOOL_SSO_COOKIE_NAME",
    "clear_school_sso_cookie",
    "read_school_sso_cookie",
]
