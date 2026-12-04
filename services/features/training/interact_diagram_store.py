"""Student diagrams saved during a live class, one hash per slide."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from services.features.training.constants import SESSION_HARD_TTL_SECONDS
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

NAME_LIMIT = 80


def _key(org_id: int, session_id: str, step_index: int) -> str:
    return f"training:org:{int(org_id)}:interact-diagram:{session_id}:{int(step_index)}"


def _decode(raw: Any) -> dict[str, Any] | None:
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed


async def save_interact_diagram(
    org_id: int,
    session_id: str,
    step_index: int,
    user_id: int,
    name: str,
    spec: dict[str, Any],
) -> None:
    """Store one student's canvas for this slide."""
    body = {
        "user_id": int(user_id),
        "name": name.strip()[:NAME_LIMIT] or f"User {user_id}",
        "spec": spec,
        "updated_at": time.time(),
    }
    redis = get_async_redis()
    if redis is None:
        raise RuntimeError("redis unavailable")
    try:
        encoded = json.dumps(body, separators=(",", ":"))
        async with redis.pipeline(transaction=False) as pipe:
            pipe.hset(_key(org_id, session_id, step_index), str(int(user_id)), encoded)
            pipe.expire(_key(org_id, session_id, step_index), SESSION_HARD_TTL_SECONDS)
            await pipe.execute()
    except REDIS_ERRORS as exc:
        logger.debug("[Training] save interact diagram failed: %s", exc)
        raise RuntimeError("redis unavailable") from exc


async def list_interact_diagrams(
    org_id: int,
    session_id: str,
    step_index: int,
) -> list[dict[str, Any]]:
    """Every saved diagram on this slide, newest first."""
    try:
        redis = get_async_redis()
        if redis is None:
            return []
        raw = await redis.hgetall(_key(org_id, session_id, step_index))
    except REDIS_ERRORS as exc:
        logger.debug("[Training] list interact diagrams failed: %s", exc)
        return []
    rows: list[dict[str, Any]] = []
    for value in (raw or {}).values():
        parsed = _decode(value)
        if parsed is None:
            continue
        spec = parsed.get("spec")
        if not isinstance(spec, dict) or not spec:
            continue
        rows.append(
            {
                "user_id": int(parsed.get("user_id") or 0),
                "name": str(parsed.get("name") or ""),
                "updated_at": float(parsed.get("updated_at") or 0),
            }
        )
    rows.sort(key=lambda item: (-float(item["updated_at"]), int(item["user_id"])))
    return rows[:80]


async def read_interact_diagram(
    org_id: int,
    session_id: str,
    step_index: int,
    user_id: int,
) -> dict[str, Any] | None:
    """One student's canvas, for the instructor to open."""
    try:
        redis = get_async_redis()
        if redis is None:
            return None
        raw = await redis.hget(_key(org_id, session_id, step_index), str(int(user_id)))
    except REDIS_ERRORS as exc:
        logger.debug("[Training] read interact diagram failed: %s", exc)
        return None
    parsed = _decode(raw)
    if parsed is None or not isinstance(parsed.get("spec"), dict):
        return None
    return {
        "user_id": int(parsed.get("user_id") or user_id),
        "name": str(parsed.get("name") or ""),
        "spec": parsed["spec"],
    }
