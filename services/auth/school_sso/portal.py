"""Public 校外登录 portal payload: school rows, jump URLs, and 加入我们."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlparse

from services.auth.school_sso.org_config import list_portal_oauth_schools
from services.auth.school_sso.registry import list_school_sso_schools
from utils.auth.config import SCHOOL_SSO_JOIN_MP_QR_URL, SCHOOL_SSO_JOIN_WECOM_QR_URL
from utils.public_https_url import normalize_external_base_url

JOIN_NAME_KEY = "auth.schoolSso.joinUs"
JOIN_HINT_KEY = "auth.schoolSso.joinHint"
JUMP_TOKEN_QUERY = "?token="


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


def school_jump_url(origin: str, jump_path: str, *, oauth_start: bool = False) -> str:
    """Absolute start URL. OAuth schools omit the token query."""
    base = (origin or "").rstrip("/")
    path = jump_path if jump_path.startswith("/") else f"/{jump_path}"
    if oauth_start:
        return f"{base}{path}"
    return f"{base}{path}{JUMP_TOKEN_QUERY}"


def school_callback_url(origin: str, slug: str) -> str:
    """Exact OAuth redirect URI registered with the school."""
    base = (origin or "").rstrip("/")
    return f"{base}/sso/{slug}/callback"


def school_sso_join_payload(origin: str) -> dict[str, str]:
    """加入我们 copy keys and optional contact QR URLs."""
    return {
        "name_key": JOIN_NAME_KEY,
        "hint_key": JOIN_HINT_KEY,
        "jump_url_template": school_jump_url(origin, "/sso/{slug}", oauth_start=True),
        "callback_url_template": school_callback_url(origin, "{slug}"),
        "wecom_qr_url": public_http_url(SCHOOL_SSO_JOIN_WECOM_QR_URL),
        "mp_qr_url": public_http_url(SCHOOL_SSO_JOIN_MP_QR_URL),
    }


def _portal_school_row(
    origin: str,
    *,
    slug: str,
    name_key: str,
    ready: bool,
    oauth_start: bool,
    pick_toast_key: str | None,
    pick_hint_key: str,
    name: str = "",
) -> dict[str, Any]:
    """One 校外登录 school row."""
    jump_path = f"/sso/{slug}"
    return {
        "slug": slug,
        "name": name,
        "name_key": name_key,
        "ready": ready,
        "jump_path": jump_path,
        "jump_url": school_jump_url(origin, jump_path, oauth_start=oauth_start),
        "callback_url": school_callback_url(origin, slug) if oauth_start else "",
        "pick_toast_key": pick_toast_key,
        "pick_hint_key": pick_hint_key,
        "login_mode": "oauth" if oauth_start else "token",
    }


async def school_sso_portal_payload(request_base: str) -> dict[str, Any]:
    """Schools plus 加入我们 fields for the 校外登录 tab."""
    origin = school_sso_public_origin(request_base)
    schools = []
    oauth_rows = await list_portal_oauth_schools()
    for row in list_school_sso_schools():
        schools.append(
            _portal_school_row(
                origin,
                slug=row.slug,
                name_key=row.name_key,
                ready=row.ready,
                oauth_start=row.oauth_start,
                pick_toast_key=row.pick_toast_key,
                pick_hint_key=row.pick_hint_key,
            )
        )
    for row in oauth_rows:
        schools.append(
            _portal_school_row(
                origin,
                slug=row["slug"],
                name_key=row["name_key"] or "",
                ready=bool(row["ready"]),
                oauth_start=True,
                pick_toast_key=None,
                pick_hint_key="auth.schoolSso.oauthHint",
                name=str(row.get("name") or ""),
            )
        )
    return {
        "origin": origin,
        "schools": schools,
        "join": school_sso_join_payload(origin),
    }
