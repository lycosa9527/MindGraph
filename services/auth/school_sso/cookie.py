"""Signed browser cookie so a school SSO login can resume without a new jump."""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Optional

from fastapi import Request, Response

from services.auth.school_sso.org_config import normalize_school_sso_slug
from services.auth.school_sso.registry import school_sso_slugs
from utils.auth.config import SCHOOL_SSO_COOKIE_DAYS
from utils.auth.jwt_secret import get_jwt_secret
from utils.auth.request_helpers import is_https

SCHOOL_SSO_COOKIE_NAME = "mg_school_sso"


def school_sso_cookie_max_age() -> int:
    """Cookie lifetime in seconds."""
    return max(1, SCHOOL_SSO_COOKIE_DAYS) * 24 * 60 * 60


def mint_school_sso_cookie_value(user_id: int, school: str, *, now: int | None = None) -> str:
    """Return ``user_id:school:exp:hmac`` for the resume cookie."""
    issued = int(time.time() if now is None else now)
    expires = issued + school_sso_cookie_max_age()
    payload = f"{int(user_id)}:{school}:{expires}"
    signature = hmac.new(get_jwt_secret().encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{signature}"


def parse_school_sso_cookie_value(raw: str | None, *, now: int | None = None) -> Optional[tuple[int, str]]:
    """Return ``(user_id, school)`` when the cookie is intact and unexpired."""
    text = (raw or "").strip()
    parts = text.split(":")
    if len(parts) != 4:
        return None
    user_raw, school, exp_raw, signature = parts
    if school not in school_sso_slugs() and normalize_school_sso_slug(school) != school:
        return None
    try:
        user_id = int(user_raw)
        expires = int(exp_raw)
    except ValueError:
        return None
    if user_id <= 0:
        return None
    current = int(time.time() if now is None else now)
    if expires < current:
        return None
    payload = f"{user_id}:{school}:{expires}"
    expected = hmac.new(get_jwt_secret().encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    return user_id, school


def set_school_sso_cookie(response: Response, request: Request, user_id: int, school: str) -> None:
    """Write the httpOnly resume cookie after a successful school login."""
    response.set_cookie(
        key=SCHOOL_SSO_COOKIE_NAME,
        value=mint_school_sso_cookie_value(user_id, school),
        httponly=True,
        secure=is_https(request),
        samesite="lax",
        path="/",
        max_age=school_sso_cookie_max_age(),
    )


def clear_school_sso_cookie(response: Response, request: Request) -> None:
    """Drop the resume cookie on logout or session kick."""
    response.delete_cookie(
        key=SCHOOL_SSO_COOKIE_NAME,
        path="/",
        samesite="lax",
        secure=is_https(request),
    )


def read_school_sso_cookie(request: Request) -> Optional[tuple[int, str]]:
    """Parse the resume cookie from the current request."""
    return parse_school_sso_cookie_value(request.cookies.get(SCHOOL_SSO_COOKIE_NAME))
