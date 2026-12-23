"""One-time Redis state for a school OAuth authorization-code login."""

from __future__ import annotations

import json
import logging
import secrets
from dataclasses import dataclass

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

    school: str
    code_verifier: str
    redirect_uri: str


def _key(state: str) -> str:
    return f"{_PREFIX}{state}"


async def mint_school_oauth_state(school: str, code_verifier: str, redirect_uri: str) -> str:
    """Store a one-time state token. Raises when Redis is unavailable."""
    redis = get_async_redis()
    if redis is None:
        raise RuntimeError("redis_unavailable")
    payload = json.dumps(
        {
            "school": school,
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


async def consume_school_oauth_state(state: str, school: str) -> SchoolOAuthState | None:
    """Return the verifier once, and only for the school in the callback path."""
    token = (state or "").strip()
    expected_school = (school or "").strip().lower()
    if not token or not expected_school:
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
    found_school = str(data.get("school") or "").strip().lower()
    verifier = str(data.get("code_verifier") or "").strip()
    redirect_uri = str(data.get("redirect_uri") or "").strip()
    if found_school != expected_school or not verifier or not redirect_uri:
        return None
    return SchoolOAuthState(school=found_school, code_verifier=verifier, redirect_uri=redirect_uri)
