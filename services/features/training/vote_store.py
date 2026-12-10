"""One choice per person on a live vote slide, counted as left versus right."""

from __future__ import annotations

import logging
from typing import Any

from services.features.training.constants import SESSION_HARD_TTL_SECONDS
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

_CHOICES = frozenset({"left", "right"})


def _key(org_id: int, session_id: str, step_index: int) -> str:
    return f"training:org:{int(org_id)}:vote:{session_id}:{int(step_index)}"


def _text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8")
    if isinstance(value, str):
        return value
    return ""


def count_choices(raw: dict[Any, Any] | None) -> dict[str, int]:
    """How many stored choices are left, and how many are right."""
    left = 0
    right = 0
    for value in (raw or {}).values():
        choice = _text(value)
        if choice == "left":
            left += 1
        elif choice == "right":
            right += 1
    return {"left": left, "right": right}


def _mine(raw: dict[Any, Any], user_id: int) -> str | None:
    text_key = str(int(user_id))
    value = raw.get(text_key)
    if value is None:
        value = raw.get(text_key.encode("utf-8"))
    choice = _text(value)
    if choice in _CHOICES:
        return choice
    return None


async def cast_vote(
    org_id: int,
    session_id: str,
    step_index: int,
    user_id: int,
    choice: str,
) -> dict[str, int]:
    """Remember this person's side and return the new counts."""
    if choice not in _CHOICES:
        raise ValueError("bad choice")
    redis = get_async_redis()
    if redis is None:
        raise RuntimeError("redis unavailable")
    key = _key(org_id, session_id, step_index)
    try:
        async with redis.pipeline(transaction=False) as pipe:
            pipe.hset(key, str(int(user_id)), choice)
            pipe.expire(key, SESSION_HARD_TTL_SECONDS)
            pipe.hgetall(key)
            rows = await pipe.execute()
    except REDIS_ERRORS as exc:
        logger.debug("[Training] cast vote failed: %s", exc)
        raise RuntimeError("redis unavailable") from exc
    stored = rows[-1] if rows else {}
    if not isinstance(stored, dict):
        stored = {}
    return count_choices(stored)


async def read_vote_tally(
    org_id: int,
    session_id: str,
    step_index: int,
    user_id: int,
) -> dict[str, Any]:
    """Counts for the slide, plus the caller's own side when they have voted."""
    try:
        redis = get_async_redis()
        if redis is None:
            return {"left": 0, "right": 0, "mine": None}
        raw = await redis.hgetall(_key(org_id, session_id, step_index))
    except REDIS_ERRORS as exc:
        logger.debug("[Training] read vote failed: %s", exc)
        return {"left": 0, "right": 0, "mine": None}
    stored = raw if isinstance(raw, dict) else {}
    counts = count_choices(stored)
    return {"left": counts["left"], "right": counts["right"], "mine": _mine(stored, user_id)}
