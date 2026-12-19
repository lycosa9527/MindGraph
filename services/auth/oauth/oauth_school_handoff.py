"""Return a school-host OAuth scan to the host that started it.

WeChat callbacks stay on ``EXTERNAL_BASE_URL``. Cookies are host-only, so a
scan started on ``yannan.mindspringedu.com`` finishes with a one-time ticket
that the school host exchanges for its own session.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
import secrets
from typing import Any, Optional
from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import RedirectResponse
from redis.exceptions import RedisError

from services.auth.oauth.oauth_constants import OAUTH_HANDOFF_PREFIX, OAUTH_HANDOFF_TTL_SECONDS
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import REDIS_ERRORS
from utils.auth.school_public_host import school_origin_from_request_host

logger = logging.getLogger(__name__)

_LUA_CONSUME_HANDOFF = """
local val = redis.call('GET', KEYS[1])
if not val then
  return false
end
redis.call('DEL', KEYS[1])
return val
"""

_HANDOFF_MINT_ATTEMPTS = 5


def oauth_return_origin_from_request(request: Request) -> str:
    """School origin for this request Host, or empty on www / reserved hosts."""
    return school_origin_from_request_host(request.headers.get("host") or "") or ""


def validated_oauth_return_origin(raw: str) -> str:
    """Keep a stored return origin only when it is still a school host."""
    text = (raw or "").strip().rstrip("/")
    if not text:
        return ""
    parsed = urlparse(text)
    if parsed.scheme != "https" or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        return ""
    origin = school_origin_from_request_host(parsed.hostname or "")
    return origin or ""


def oauth_return_redirect(path: str, return_origin: str) -> RedirectResponse:
    """Send the browser back to the school host when the scan started there."""
    origin = validated_oauth_return_origin(return_origin)
    target = path if path.startswith("/") else f"/{path}"
    headers = {"Referrer-Policy": "no-referrer"}
    if origin:
        return RedirectResponse(url=f"{origin}{target}", status_code=303, headers=headers)
    return RedirectResponse(url=target, status_code=303, headers=headers)


def _handoff_key(ticket: str) -> str:
    return f"{OAUTH_HANDOFF_PREFIX}{ticket}"


async def mint_oauth_handoff_ticket(*, user_id: int, method: str, return_origin: str) -> str:
    """Store a one-time school-host login ticket."""
    origin = validated_oauth_return_origin(return_origin)
    if not origin or user_id <= 0:
        raise RuntimeError("oauth_handoff_invalid")
    redis = get_async_redis()
    if redis is None:
        raise RuntimeError("redis_unavailable")
    payload: dict[str, Any] = {
        "user_id": int(user_id),
        "method": (method or "").strip() or "oauth_wechat",
        "return_origin": origin,
    }
    for _ in range(_HANDOFF_MINT_ATTEMPTS):
        ticket = secrets.token_urlsafe(32)
        try:
            ok = await redis.set(
                _handoff_key(ticket),
                json.dumps(payload),
                ex=OAUTH_HANDOFF_TTL_SECONDS,
                nx=True,
            )
        except REDIS_ERRORS as exc:
            logger.error("OAuth handoff mint failed: %s", exc)
            raise RuntimeError("oauth_handoff_mint_failed") from exc
        if ok:
            return ticket
    raise RuntimeError("oauth_handoff_mint_failed")


def _parse_handoff_payload(raw: object) -> Optional[dict[str, Any]]:
    if not raw:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if not isinstance(raw, str):
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    user_id = data.get("user_id")
    origin = validated_oauth_return_origin(str(data.get("return_origin") or ""))
    if not isinstance(user_id, int) or user_id <= 0 or not origin:
        return None
    return {
        "user_id": user_id,
        "method": str(data.get("method") or "oauth_wechat"),
        "return_origin": origin,
    }


async def peek_oauth_handoff_ticket(ticket: str) -> Optional[dict[str, Any]]:
    """Load a school-host login ticket without deleting it."""
    stripped = (ticket or "").strip()
    if not stripped:
        return None
    redis = get_async_redis()
    if redis is None:
        return None
    try:
        raw = await redis.get(_handoff_key(stripped))
    except RedisError as exc:
        logger.warning("OAuth handoff peek redis error: %s", exc)
        return None
    return _parse_handoff_payload(raw)


async def consume_oauth_handoff_ticket(ticket: str) -> Optional[dict[str, Any]]:
    """Load and delete a school-host login ticket."""
    stripped = (ticket or "").strip()
    if not stripped:
        return None
    redis = get_async_redis()
    if redis is None:
        return None
    try:
        raw = await redis.eval(_LUA_CONSUME_HANDOFF, 1, _handoff_key(stripped))
    except RedisError as exc:
        logger.warning("OAuth handoff consume redis error: %s", exc)
        return None
    return _parse_handoff_payload(raw)


def request_matches_return_origin(request: Request, return_origin: str) -> bool:
    """True when this Host is the school host named on the ticket."""
    expected = validated_oauth_return_origin(return_origin)
    actual = school_origin_from_request_host(request.headers.get("host") or "")
    return bool(expected and actual and expected == actual)
