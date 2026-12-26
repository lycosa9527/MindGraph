"""Map an OAuth userinfo document onto a school SSO profile."""

from __future__ import annotations

import logging
from typing import Any

from services.auth.school_sso.oauth_config import SchoolOAuthSettings
from services.auth.school_sso.types import SchoolSsoProfile

logger = logging.getLogger(__name__)

_SUBJECT_KEYS = (
    "sub",
    "userId",
    "user_id",
    "userid",
    "uid",
    "id",
    "accountId",
    "account_id",
)
_NAME_KEYS = (
    "name",
    "nickname",
    "preferred_username",
    "realName",
    "real_name",
    "displayName",
    "display_name",
    "userName",
    "username",
    "nickName",
)


def _unwrap(data: Any) -> dict[str, Any]:
    """Accept a bare object or a common data/result/user envelope."""
    if not isinstance(data, dict):
        return {}
    for key in ("data", "result", "user"):
        nested = data.get(key)
        if isinstance(nested, dict):
            return nested
    return data


def _first_text(payload: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        raw = payload.get(key)
        if isinstance(raw, bool) or not isinstance(raw, (str, int)):
            continue
        text = str(raw).strip()
        if text:
            return text
    return ""


def profile_from_userinfo(settings: SchoolOAuthSettings, data: Any) -> SchoolSsoProfile | None:
    """Read a stable subject and display name from the school's userinfo JSON."""
    payload = _unwrap(data)
    subject = _first_text(payload, _SUBJECT_KEYS)
    if not subject or len(subject) > 128 or "\x00" in subject:
        logger.warning("School OAuth userinfo invalid subject school=%s", settings.slug)
        return None
    display_name = _first_text(payload, _NAME_KEYS) or settings.org_name
    return SchoolSsoProfile(
        school=settings.slug,
        subject=subject,
        display_name=display_name[:100],
        org_code=settings.org_code,
        org_name=settings.org_name,
        org_id=settings.org_id,
    )
