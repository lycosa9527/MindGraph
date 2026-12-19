# School SSO adapter template

Copy this when the next school jumps with `?token=` and exposes a user-info API. Bayi stays a special decrypt adapter; do not copy Bayi for a token + user-info school.

Replace every `NEWSCHOOL` / `newschool` / `NEW SCHOOL` marker. Keep the file under 200 lines.

## 1. Adapter

Create `services/auth/school_sso/newschool_adapter.py`:

```python
"""NEW SCHOOL adapter: jump token plus their user-info API."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlencode, urlparse, urlunparse

import httpx2

from services.auth.school_sso.types import SchoolSsoAdapter, SchoolSsoProfile
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, JSON_PARSE_ERRORS
from utils.auth.config import (
    NEWSCHOOL_DEFAULT_ORG_CODE,
    NEWSCHOOL_ORG_DISPLAY_NAME,
    NEWSCHOOL_USERINFO_METHOD,
    NEWSCHOOL_USERINFO_TIMEOUT_SECONDS,
    NEWSCHOOL_USERINFO_TOKEN_MODE,
    NEWSCHOOL_USERINFO_TOKEN_PARAM,
    NEWSCHOOL_USERINFO_URL,
)

logger = logging.getLogger(__name__)

SCHOOL_SSO_NEWSCHOOL = "newschool"
_SUBJECT_KEYS = ("userId", "user_id", "userid", "uid", "id", "accountId", "account_id")
_NAME_KEYS = ("name", "realName", "real_name", "displayName", "display_name", "userName", "username", "nickName")
_HTTP_ERRORS = (httpx2.HTTPError, *BACKGROUND_INFRA_ERRORS)


def newschool_adapter_ready() -> bool:
    """True when the school user-info URL is an http(s) endpoint."""
    parsed = urlparse((NEWSCHOOL_USERINFO_URL or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _unwrap_payload(data: Any) -> dict[str, Any]:
    """Accept a bare object or a common envelope."""
    if not isinstance(data, dict):
        return {}
    for key in ("data", "result", "user"):
        nested = data.get(key)
        if isinstance(nested, dict):
            return nested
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


def parse_newschool_userinfo(data: Any) -> SchoolSsoProfile | None:
    """Map the school user-info JSON onto a local SSO profile."""
    payload = _unwrap_payload(data)
    subject = _first_text(payload, _SUBJECT_KEYS)
    if not subject:
        logger.warning("NEW SCHOOL userinfo missing a stable user id; keys=%s", sorted(payload.keys()))
        return None
    display_name = _first_text(payload, _NAME_KEYS) or NEWSCHOOL_ORG_DISPLAY_NAME
    return SchoolSsoProfile(
        school=SCHOOL_SSO_NEWSCHOOL,
        subject=subject[:128],
        display_name=display_name[:100],
        org_code=NEWSCHOOL_DEFAULT_ORG_CODE,
        org_name=NEWSCHOOL_ORG_DISPLAY_NAME,
    )


def _userinfo_request(token: str) -> tuple[str, dict[str, str]]:
    """Build the outbound user-info URL and headers for the configured token mode."""
    url = NEWSCHOOL_USERINFO_URL.strip()
    headers = {"Accept": "application/json"}
    mode = (NEWSCHOOL_USERINFO_TOKEN_MODE or "bearer").strip().lower()
    param = (NEWSCHOOL_USERINFO_TOKEN_PARAM or "token").strip() or "token"
    if mode == "query":
        parsed = urlparse(url)
        extra = urlencode({param: token})
        query = parsed.query
        joined = f"{query}&{extra}" if query else extra
        return urlunparse(parsed._replace(query=joined)), headers
    if mode == "header":
        headers[param] = token
        return url, headers
    headers["Authorization"] = f"Bearer {token}"
    return url, headers


async def resolve_newschool_profile(token: str, _client_ip: str) -> SchoolSsoProfile | None:
    """Resolve a jump token through the school user-info API."""
    if not newschool_adapter_ready():
        logger.warning("NEW SCHOOL SSO is not configured")
        return None
    cleaned = (token or "").strip()
    if not cleaned:
        return None
    url, headers = _userinfo_request(cleaned)
    method = (NEWSCHOOL_USERINFO_METHOD or "GET").strip().upper()
    timeout = httpx2.Timeout(NEWSCHOOL_USERINFO_TIMEOUT_SECONDS, connect=5.0)
    try:
        async with httpx2.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            if method == "POST":
                response = await client.post(url, headers=headers)
            else:
                response = await client.get(url, headers=headers)
            response.raise_for_status()
            payload = response.json()
    except _HTTP_ERRORS as exc:
        logger.warning("NEW SCHOOL userinfo request failed: %s", exc)
        return None
    except JSON_PARSE_ERRORS as exc:
        logger.warning("NEW SCHOOL userinfo JSON invalid: %s", exc)
        return None
    return parse_newschool_userinfo(payload)


NEWSCHOOL_ADAPTER = SchoolSsoAdapter(
    slug=SCHOOL_SSO_NEWSCHOOL,
    name_key="auth.schoolSso.newschoolName",
    pick_hint_key="auth.schoolSso.jumpHint",
    ready=newschool_adapter_ready,
    resolve=resolve_newschool_profile,
    # pick_toast_key="auth.schoolSso.newschoolHint",  # only if portal click needs a toast
    # prompt_missing_name=True,  # only if the school cannot send a name
    # placeholder_display_name="新学校用户",
)
```

Portal copy, jump aliases, legacy-account lookup, and the name-save prompt all live on `SchoolSsoAdapter`. Leave the optional fields off unless that school needs them.

## 2. Register

In `services/auth/school_sso/registry.py`, import `NEWSCHOOL_ADAPTER` and append it to `_ADAPTERS`.

Add `SCHOOL_SSO_NEWSCHOOL = "newschool"` in `models/domain/school_sso.py` if you want a named constant. The slug string on the adapter is what the portal uses.

## 3. Env

In `utils/auth/config.py`, `models/domain/env_settings.py`, and `env.example`:

```bash
NEWSCHOOL_USERINFO_URL=
NEWSCHOOL_DEFAULT_ORG_CODE=NEWSCHOOL-001
NEWSCHOOL_ORG_DISPLAY_NAME=新学校
NEWSCHOOL_USERINFO_TOKEN_MODE=bearer
NEWSCHOOL_USERINFO_TOKEN_PARAM=token
NEWSCHOOL_USERINFO_METHOD=GET
NEWSCHOOL_USERINFO_TIMEOUT_SECONDS=8
```

Until the URL is set, the school stays listed as not ready.

## 4. Copy

Add `auth.schoolSso.newschoolName` in `zh/auth.ts`, then `en`. Fill other locales only for the missing key. Run `npm run i18n:build-zhtw` for zh-tw.

## 5. Jump

The partner uses `https://<host>/sso/newschool?token=...`. Existing `/sso/{school}` routing picks the adapter up from the registry. Do not hardcode the new slug in the Vue panel.
