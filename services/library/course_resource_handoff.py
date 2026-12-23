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

logger = logging.getLogger(__name__)

COURSE_HANDOFF_PREFIX = "course:handoff:"
COURSE_SESSION_PREFIX = "course:session:"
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


async def mint_course_handoff_ticket(*, user_id: int, share_token: str, return_origin: str) -> str:
    """Store a one-time course-host ticket."""
    if user_id <= 0 or not share_token.strip():
        raise RuntimeError("course_handoff_invalid")
    redis = get_async_redis()
    if redis is None:
        raise RuntimeError("redis_unavailable")
    payload = {
        "user_id": int(user_id),
        "share_token": share_token.strip(),
        "return_origin": (return_origin or "").strip(),
    }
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


def _parse_payload(raw: object) -> dict[str, Any] | None:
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
    share_token = str(data.get("share_token") or "").strip()
    if not isinstance(user_id, int) or user_id <= 0 or not share_token:
        return None
    return {
        "user_id": user_id,
        "share_token": share_token,
        "return_origin": str(data.get("return_origin") or ""),
    }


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


async def mint_course_session(user_id: int, return_origin: str = "") -> str:
    """Create a course-host session id for a signed-in viewer."""
    if user_id <= 0:
        raise RuntimeError("course_session_invalid")
    redis = get_async_redis()
    if redis is None:
        raise RuntimeError("redis_unavailable")
    session_id = secrets.token_urlsafe(32)
    payload = json.dumps(
        {
            "user_id": int(user_id),
            "return_origin": (return_origin or "").strip(),
        }
    )
    try:
        await redis.set(
            _session_key(session_id),
            payload,
            ex=COURSE_SESSION_TTL_SECONDS,
        )
    except REDIS_ERRORS as exc:
        logger.error("Course session mint failed: %s", exc)
        raise RuntimeError("course_session_mint_failed") from exc
    return session_id


def _parse_session(raw: object) -> dict[str, Any] | None:
    if raw is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if not isinstance(raw, str) or not raw:
        return None
    if raw.isdigit():
        user_id = int(raw)
        return {"user_id": user_id, "return_origin": ""} if user_id > 0 else None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    user_id = data.get("user_id")
    if not isinstance(user_id, int) or user_id <= 0:
        return None
    return {
        "user_id": user_id,
        "return_origin": str(data.get("return_origin") or ""),
    }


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
    return _parse_session(raw)


async def course_session_user_id(session_id: str) -> int | None:
    """Return the viewer user id for a course-host cookie."""
    payload = await course_session_payload(session_id)
    if payload is None:
        return None
    return int(payload["user_id"])
