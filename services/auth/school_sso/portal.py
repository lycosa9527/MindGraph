"""Public 校外登录 portal payload: origin and 加入我们."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlparse

from services.auth.school_sso.oauth_pkce import oauth_redirect_uri
from utils.auth.config import SCHOOL_SSO_JOIN_MP_QR_URL, SCHOOL_SSO_JOIN_WECOM_QR_URL
from utils.public_https_url import normalize_external_base_url

JOIN_NAME_KEY = "auth.schoolSso.joinUs"
JOIN_HINT_KEY = "auth.schoolSso.joinHint"


def public_http_url(raw: str | None) -> str:
    """Return an http(s) URL, or empty when the value is unusable."""
    text = (raw or "").strip()
    parsed = urlparse(text)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return text
    return ""


def school_sso_public_origin(request_base: str) -> str:
    """Public site origin from EXTERNAL_BASE_URL, else the current request."""
    env_origin = normalize_external_base_url(os.getenv("EXTERNAL_BASE_URL", ""))
    if env_origin:
        return env_origin.rstrip("/")
    request_origin = normalize_external_base_url(request_base)
    if request_origin:
        return request_origin.rstrip("/")
    return (request_base or "").strip().rstrip("/")


def school_jump_url(origin: str, jump_path: str) -> str:
    """Absolute OAuth start URL for a school slug path."""
    base = (origin or "").rstrip("/")
    path = jump_path if jump_path.startswith("/") else f"/{jump_path}"
    return f"{base}{path}"


def school_sso_join_payload(origin: str) -> dict[str, str]:
    """加入我们 copy keys and optional contact QR URLs."""
    return {
        "name_key": JOIN_NAME_KEY,
        "hint_key": JOIN_HINT_KEY,
        "jump_url_template": school_jump_url(origin, "/sso/{slug}"),
        "callback_url_template": oauth_redirect_uri(origin, "{slug}"),
        "wecom_qr_url": public_http_url(SCHOOL_SSO_JOIN_WECOM_QR_URL),
        "mp_qr_url": public_http_url(SCHOOL_SSO_JOIN_MP_QR_URL),
    }


async def school_sso_portal_payload(request_base: str) -> dict[str, Any]:
    """加入我们 fields for the 校外登录 tab. School rows stay off the public list."""
    origin = school_sso_public_origin(request_base)
    return {
        "origin": origin,
        "schools": [],
        "join": school_sso_join_payload(origin),
    }
