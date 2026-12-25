"""One-time Redis state for a school OAuth authorization-code login."""

from __future__ import annotations

import json
import logging
import secrets
from dataclasses import dataclass

from services.auth.school_sso.oauth_config import SchoolOAuthSettings
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import JSON_PARSE_ERRORS, REDIS_ERRORS

logger = logging.getLogger(__name__)

_PREFIX = "school_sso:oauth:"
_TTL_SECONDS = 600
_CONSUME = """
local val = redis.call('GET', KEYS[1])
if not val then
  return false
end
redis.call('DEL', KEYS[1])
return val
"""


@dataclass(frozen=True)
class SchoolOAuthState:
    """Stored PKCE verifier for one authorize round trip."""

    code_verifier: str
    redirect_uri: str
    return_path: str


def _key(state: str) -> str:
    return f"{_PREFIX}{state}"


def _return_path(value: str) -> str:
    """Only allow local application paths, never an absolute or network-path URL."""
    if not value.startswith("/") or value.startswith("//") or "\\" in value or len(value) > 2048:
        return "/"
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return "/"
    return value


async def mint_school_oauth_state(
    settings: SchoolOAuthSettings, code_verifier: str, redirect_uri: str, return_path: str
) -> str:
    """Store a one-time state token. Raises when Redis is unavailable."""
    redis = get_async_redis()
    if redis is None:
        raise RuntimeError("redis_unavailable")
    payload = json.dumps(
        {
            "school": settings.slug,
            "org_id": settings.org_id,
            "client_id": settings.client_id,
            "return_path": _return_path(return_path),
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
        }
    )
    for _attempt in range(3):
        state = secrets.token_urlsafe(32)
        try:
            stored = await redis.set(_key(state), payload, ex=_TTL_SECONDS, nx=True)
        except REDIS_ERRORS as exc:
            logger.error("School OAuth state mint failed: %s", exc)
            raise RuntimeError("school_oauth_state_failed") from exc
        if stored:
            return state
    raise RuntimeError("school_oauth_state_failed")


async def consume_school_oauth_state(state: str, settings: SchoolOAuthSettings) -> SchoolOAuthState | None:
    """Return the verifier once, and only for the school in the callback path."""
    token = (state or "").strip()
    if not token:
        return None
    redis = get_async_redis()
    if redis is None:
        return None
    try:
        raw = await redis.eval(_CONSUME, 1, _key(token))
    except REDIS_ERRORS as exc:
        logger.warning("School OAuth state consume failed: %s", exc)
        return None
    if not raw:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    try:
        data = json.loads(raw)
    except JSON_PARSE_ERRORS:
        return None
    if not isinstance(data, dict):
        return None
    if data.get("school") != settings.slug or data.get("org_id") != settings.org_id:
        return None
    if data.get("client_id") != settings.client_id:
        return None
    verifier = str(data.get("code_verifier") or "").strip()
    redirect_uri = str(data.get("redirect_uri") or "").strip()
    if not verifier or not redirect_uri:
        return None
    return SchoolOAuthState(verifier, redirect_uri, _return_path(str(data.get("return_path") or "/")))
