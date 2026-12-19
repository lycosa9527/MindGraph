"""雁南小学 adapter: jump token plus their user-info API."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlencode, urlparse, urlunparse

import httpx2

from models.domain.school_sso import SCHOOL_SSO_YANNAN
from services.auth.school_sso.types import SchoolSsoAdapter, SchoolSsoProfile
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, JSON_PARSE_ERRORS
from utils.auth.config import (
    YANNAN_DEFAULT_ORG_CODE,
    YANNAN_ORG_DISPLAY_NAME,
    YANNAN_USERINFO_METHOD,
    YANNAN_USERINFO_TIMEOUT_SECONDS,
    YANNAN_USERINFO_TOKEN_MODE,
    YANNAN_USERINFO_TOKEN_PARAM,
    YANNAN_USERINFO_URL,
)

logger = logging.getLogger(__name__)

_SUBJECT_KEYS = ("userId", "user_id", "userid", "uid", "id", "accountId", "account_id")
_NAME_KEYS = ("name", "realName", "real_name", "displayName", "display_name", "userName", "username", "nickName")
_HTTP_ERRORS = (httpx2.HTTPError, *BACKGROUND_INFRA_ERRORS)


def yannan_adapter_ready() -> bool:
    """True when the school user-info URL is an http(s) endpoint."""
    parsed = urlparse((YANNAN_USERINFO_URL or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _unwrap_payload(data: Any) -> dict[str, Any]:
    """Accept a bare object or a common ``{data: {...}}`` envelope."""
    if not isinstance(data, dict):
        return {}
    nested = data.get("data")
    if isinstance(nested, dict):
        return nested
    result = data.get("result")
    if isinstance(result, dict):
        return result
    user = data.get("user")
    if isinstance(user, dict):
        return user
    return data


def _first_text(payload: dict[str, Any], keys: tuple[str, ...]) -> str:
    """Return the first non-empty string-like field."""
    for key in keys:
        raw = payload.get(key)
        if raw is None:
            continue
        text = str(raw).strip()
        if text:
            return text
    return ""


def parse_yannan_userinfo(data: Any) -> SchoolSsoProfile | None:
    """Map the school user-info JSON onto a local SSO profile."""
    payload = _unwrap_payload(data)
    subject = _first_text(payload, _SUBJECT_KEYS)
    if not subject:
        logger.warning("Yannan userinfo missing a stable user id; keys=%s", sorted(payload.keys()))
        return None
    display_name = _first_text(payload, _NAME_KEYS) or YANNAN_ORG_DISPLAY_NAME
    return SchoolSsoProfile(
        school=SCHOOL_SSO_YANNAN,
        subject=subject[:128],
        display_name=display_name[:100],
        org_code=YANNAN_DEFAULT_ORG_CODE,
        org_name=YANNAN_ORG_DISPLAY_NAME,
    )


def _userinfo_request(token: str) -> tuple[str, dict[str, str]]:
    """Build the outbound user-info URL and headers for the configured token mode."""
    url = YANNAN_USERINFO_URL.strip()
    headers = {"Accept": "application/json"}
    mode = (YANNAN_USERINFO_TOKEN_MODE or "bearer").strip().lower()
    param = (YANNAN_USERINFO_TOKEN_PARAM or "token").strip() or "token"
    if mode == "query":
        parsed = urlparse(url)
        query = parsed.query
        extra = urlencode({param: token})
        joined = f"{query}&{extra}" if query else extra
        url = urlunparse(parsed._replace(query=joined))
        return url, headers
    if mode == "header":
        headers[param] = token
        return url, headers
    headers["Authorization"] = f"Bearer {token}"
    return url, headers


async def fetch_yannan_userinfo(token: str) -> SchoolSsoProfile | None:
    """Call the school user-info API with the jump token."""
    if not yannan_adapter_ready():
        logger.warning("Yannan school SSO is not configured")
        return None
    cleaned = (token or "").strip()
    if not cleaned:
        return None
    url, headers = _userinfo_request(cleaned)
    method = (YANNAN_USERINFO_METHOD or "GET").strip().upper()
    timeout = httpx2.Timeout(YANNAN_USERINFO_TIMEOUT_SECONDS, connect=5.0)
    try:
        async with httpx2.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            if method == "POST":
                response = await client.post(url, headers=headers)
            else:
                response = await client.get(url, headers=headers)
            response.raise_for_status()
            payload = response.json()
    except _HTTP_ERRORS as exc:
        logger.warning("Yannan userinfo request failed: %s", exc)
        return None
    except JSON_PARSE_ERRORS as exc:
        logger.warning("Yannan userinfo JSON invalid: %s", exc)
        return None
    return parse_yannan_userinfo(payload)


async def resolve_yannan_profile(token: str, _client_ip: str) -> SchoolSsoProfile | None:
    """Resolve a 雁南小学 jump token through their user-info API."""
    return await fetch_yannan_userinfo(token)


YANNAN_ADAPTER = SchoolSsoAdapter(
    slug=SCHOOL_SSO_YANNAN,
    name_key="auth.schoolSso.yannanName",
    pick_hint_key="auth.schoolSso.jumpHint",
    ready=yannan_adapter_ready,
    resolve=resolve_yannan_profile,
)
