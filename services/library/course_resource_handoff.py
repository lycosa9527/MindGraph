"""One-time tickets and course-host cookies for AI course resources.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
import secrets
from typing import Any

from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import REDIS_ERRORS
from utils.auth.course_resource_host import sanitize_return_origin

logger = logging.getLogger(__name__)

COURSE_HANDOFF_PREFIX = "course:handoff:"
COURSE_SESSION_PREFIX = "course:session:"
COURSE_USER_SESSIONS_PREFIX = "course:user:"
COURSE_HANDOFF_TTL_SECONDS = 60
COURSE_SESSION_TTL_SECONDS = 8 * 60 * 60
COURSE_COOKIE_NAME = "mg_course"

_LUA_CONSUME = """
local val = redis.call('GET', KEYS[1])
if not val then
  return false
end
redis.call('DEL', KEYS[1])
return val
"""


def _handoff_key(ticket: str) -> str:
    return f"{COURSE_HANDOFF_PREFIX}{ticket}"


def _session_key(session_id: str) -> str:
    return f"{COURSE_SESSION_PREFIX}{session_id}"


def _user_sessions_key(user_id: int) -> str:
    return f"{COURSE_USER_SESSIONS_PREFIX}{int(user_id)}"


def _decode_redis_text(raw: object) -> str:
    if isinstance(raw, bytes):
        return raw.decode("utf-8")
    return str(raw or "")


async def mint_course_handoff_ticket(*, user_id: int, share_token: str, return_origin: str) -> str:
    """Store a one-time course-host ticket."""
    if user_id <= 0 or not share_token.strip():
        raise RuntimeError("course_handoff_invalid")
    redis = get_async_redis()
    if redis is None:
        raise RuntimeError("redis_unavailable")
    payload = _session_fields(user_id, share_token, return_origin)
    for _ in range(5):
        ticket = secrets.token_urlsafe(32)
        try:
            ok = await redis.set(
                _handoff_key(ticket),
                json.dumps(payload),
                ex=COURSE_HANDOFF_TTL_SECONDS,
                nx=True,
            )
        except REDIS_ERRORS as exc:
            logger.error("Course handoff mint failed: %s", exc)
            raise RuntimeError("course_handoff_mint_failed") from exc
        if ok:
            return ticket
    raise RuntimeError("course_handoff_mint_failed")


def _session_fields(user_id: int, share_token: str, return_origin: str) -> dict[str, Any]:
    return {
        "user_id": int(user_id),
        "share_token": share_token.strip(),
        "return_origin": sanitize_return_origin(return_origin),
    }


def _parse_payload(raw: object) -> dict[str, Any] | None:
    if not raw:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    user_id = data.get("user_id")
    share_token = str(data.get("share_token") or "").strip()
    if not isinstance(user_id, int) or user_id <= 0 or not share_token:
        return None
    return _session_fields(user_id, share_token, str(data.get("return_origin") or ""))


async def consume_course_handoff_ticket(ticket: str) -> dict[str, Any] | None:
    """Load and delete a course-host ticket."""
    stripped = (ticket or "").strip()
    if not stripped:
        return None
    redis = get_async_redis()
    if redis is None:
        return None
    try:
        raw = await redis.eval(_LUA_CONSUME, 1, _handoff_key(stripped))
    except REDIS_ERRORS as exc:
        logger.warning("Course handoff consume redis error: %s", exc)
        return None
    return _parse_payload(raw)


async def mint_course_session(user_id: int, return_origin: str = "", share_token: str = "") -> str:
    """Create a course-host session id for a signed-in viewer."""
    token = (share_token or "").strip()
    if user_id <= 0 or not token:
        raise RuntimeError("course_session_invalid")
    redis = get_async_redis()
    if redis is None:
        raise RuntimeError("redis_unavailable")
    session_id = secrets.token_urlsafe(32)
    payload = json.dumps(_session_fields(user_id, token, return_origin))
    try:
        pipe = redis.pipeline()
        pipe.set(
            _session_key(session_id),
            payload,
            ex=COURSE_SESSION_TTL_SECONDS,
        )
        user_key = _user_sessions_key(user_id)
        pipe.sadd(user_key, session_id)
        pipe.expire(user_key, COURSE_SESSION_TTL_SECONDS)
        await pipe.execute()
    except REDIS_ERRORS as exc:
        logger.error("Course session mint failed: %s", exc)
        raise RuntimeError("course_session_mint_failed") from exc
    return session_id


async def revoke_course_sessions_for_user(user_id: int) -> None:
    """Drop every course-host session for a signed-out MindGraph account."""
    if user_id <= 0:
        return
    redis = get_async_redis()
    if redis is None:
        return
    user_key = _user_sessions_key(user_id)
    try:
        members = await redis.smembers(user_key)
        session_keys = [_session_key(_decode_redis_text(member)) for member in members if member]
        if session_keys:
            await redis.delete(*session_keys)
        await redis.delete(user_key)
    except REDIS_ERRORS as exc:
        logger.warning("Course session revoke redis error: %s", exc)


async def course_session_payload(session_id: str) -> dict[str, Any] | None:
    """Return the course-host session payload for a cookie."""
    stripped = (session_id or "").strip()
    if not stripped:
        return None
    redis = get_async_redis()
    if redis is None:
        return None
    try:
        raw = await redis.get(_session_key(stripped))
    except REDIS_ERRORS as exc:
        logger.warning("Course session read redis error: %s", exc)
        return None
    return _parse_payload(raw)
