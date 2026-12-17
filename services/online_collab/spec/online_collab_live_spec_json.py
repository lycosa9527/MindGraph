"""
RedisJSON storage for ``workshop:live_spec:{code}`` on Redis 8+.

Live-spec reads and writes use ``JSON.GET``, ``JSON.SET``, and ``JSON.MERGE``.
The application requires Redis >= 8.0 at startup when collab is enabled
(see :func:`check_online_collab_redis_version`).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from redis.exceptions import RedisError

from services.infrastructure.monitoring.ws_metrics import (
    record_ws_redisjson_failure_total,
)
from services.online_collab.redis.online_collab_redis_keys import (
    code_to_diagram_key,
    live_spec_key,
    session_closing_key,
    session_key,
)

logger = logging.getLogger(__name__)


def _record_failure() -> None:
    """Best-effort metric increment that never raises."""
    try:
        record_ws_redisjson_failure_total()
    except (AttributeError, TypeError, ValueError, OSError, RuntimeError):
        pass


_JSON_GET_PREVIEW_MAX_CHARS = 160


def _preview_json_get_raw(raw: Any) -> str:
    """Short, bounded summary for logs (never dumps full diagram payloads)."""
    if raw is None:
        return "(nil)"
    if isinstance(raw, dict):
        sk = sorted(str(k) for k in raw.keys())
        preview_keys = ",".join(sk[:8])
        extra = ",…" if len(raw) > 8 else ""
        return f"<dict n={len(raw)} keys={preview_keys}{extra}>"
    if isinstance(raw, list):
        return f"<list len={len(raw)}>"
    if isinstance(raw, (bytes, bytearray, memoryview)):
        decoded = bytes(raw).decode("utf-8", errors="replace").strip()
        tail = len(decoded) > _JSON_GET_PREVIEW_MAX_CHARS
        body = decoded[:_JSON_GET_PREVIEW_MAX_CHARS]
        return f"{body}… [trunc]" if tail else body
    if isinstance(raw, str):
        stripped = raw.strip()
        tail = len(stripped) > _JSON_GET_PREVIEW_MAX_CHARS
        body = stripped[:_JSON_GET_PREVIEW_MAX_CHARS]
        return f"{body}… [trunc]" if tail else body
    text = repr(raw)
    tail = len(text) > _JSON_GET_PREVIEW_MAX_CHARS
    body = text[:_JSON_GET_PREVIEW_MAX_CHARS]
    return f"{body}… [trunc]" if tail else body


_JSON_GET_UNWRAP_MAX = 8


def parse_json_get_bulk(raw: Any) -> Optional[Dict[str, Any]]:
    """
    Normalize a ``JSON.GET`` bulk response (path ``$``) to a document dict.

    With RESP3 and ``decode_responses=True``, redis-py may deliver the JSON
    payload as native ``dict`` / ``list`` aggregates instead of encoded
    strings. This helper unwraps the historical ``[{...}]`` shape, parses
    string/bytes payloads, and returns ``None`` for empty or non-object
    roots.
    """
    cursor: Any = raw
    for _ in range(_JSON_GET_UNWRAP_MAX):
        if cursor is None:
            return None
        if isinstance(cursor, dict):
            return cursor
        if isinstance(cursor, list):
            if not cursor:
                return None
            cursor = cursor[0]
            continue
        if isinstance(cursor, (bytes, bytearray, memoryview)):
            try:
                cursor = bytes(cursor).decode("utf-8", errors="replace")
            except (TypeError, UnicodeDecodeError, ValueError):
                return None
            continue
        if isinstance(cursor, str):
            stripped = cursor.strip()
            if not stripped:
                return None
            try:
                cursor = json.loads(stripped)
            except (json.JSONDecodeError, TypeError, ValueError):
                return None
            continue
        return None
    return None


async def json_get_live_spec(redis: Any, code: str) -> Optional[Dict[str, Any]]:
    """``JSON.GET`` the live spec document; returns ``None`` on any failure."""
    try:
        raw = await redis.execute_command("JSON.GET", live_spec_key(code), "$")
    except RedisError as exc:
        logger.debug("[LiveSpecJSON] JSON.GET error code=%s: %s", code, exc)
        _record_failure()
        return None
    parsed = parse_json_get_bulk(raw)
    if parsed is None:
        key = live_spec_key(code)
        logger.debug(
            "[LiveSpecJSON] JSON.GET root unparsed code=%s key=%s raw_type=%s raw_preview=%s",
            code,
            key,
            type(raw).__name__,
            _preview_json_get_raw(raw),
        )
    return parsed


_SEED_IF_ACTIVE = """
if redis.call('EXISTS', KEYS[2]) == 1 or redis.call('EXISTS', KEYS[3]) == 0
    or redis.call('GET', KEYS[4]) ~= ARGV[1] then
    return 0
end
if redis.call('JSON.SET', KEYS[1], '$', ARGV[2], 'NX') then
    redis.call('EXPIRE', KEYS[1], ARGV[3])
    redis.call('EXPIRE', KEYS[4], ARGV[3], 'GT')
    return 1
end
return 2
"""


async def json_seed_live_spec(
    redis: Any, code: str, diagram_id: str, document: Dict[str, Any], ttl_sec: int
) -> Dict[str, Any]:
    """Never overwrite a concurrent editor's snapshot, even after a failed JSON.GET."""
    result = await redis.eval(
        _SEED_IF_ACTIVE,
        4,
        live_spec_key(code),
        session_closing_key(code),
        session_key(code),
        code_to_diagram_key(code),
        diagram_id,
        json.dumps(document),
        ttl_sec,
    )
    if result == 1:
        return document
    if result == 2:
        return await json_get_live_spec(redis, code) or {}
    return {}
