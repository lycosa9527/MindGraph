"""Library list for the diagram cache: PostgreSQL load, Redis list cache, pagination.

Writers only delete the list, so NX alone cannot stop a reader that loaded
before a save from putting the old list back. Every invalidation therefore
also replaces a generation token, and a reader fills the cache only if the
token it read before its database load is still current (checked in Lua).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
import uuid
from typing import Any, Dict, List, Optional

import orjson
from sqlalchemy import desc, select

from models.domain.diagrams import Diagram
from services.diagram.source_channel import list_items_missing_source_channel_field
from services.diagram_shares.access import annotate_library_shares, items_missing_share_role
from services.redis import keys as _keys
from services.redis.cache._redis_diagram_cache_helpers import CACHE_TTL, USER_LIST_KEY
from services.utils.error_types import DATABASE_ERRORS, REDIS_ERRORS
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)

USER_LIST_GEN_KEY = _keys.DIAGRAMS_USER_LIST_GEN
# Outlives any list entry, so a token cannot expire while a reader still holds it.
_GENERATION_TTL = CACHE_TTL * 2

_FILL_IF_GENERATION_LUA = """
if (redis.call('GET', KEYS[2]) or '') ~= ARGV[1] then
  return 0
end
if redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3], 'NX') then
  return 1
end
return 0
"""


class _ScriptHolder:
    """Registered script per client (EVALSHA after the first call)."""

    script: Any = None
    client: Any = None


def _list_item(row: Any) -> Dict[str, Any]:
    updated_at = row.updated_at
    expires_at = row.workshop_expires_at
    return {
        "id": row.id,
        "title": row.title,
        "diagram_type": row.diagram_type,
        "thumbnail": row.thumbnail,
        "updated_at": updated_at.isoformat() if updated_at is not None else None,
        "is_pinned": row.is_pinned,
        "folder_id": row.folder_id,
        "source_channel": row.source_channel,
        "workshop_code": row.workshop_code or None,
        "workshop_expires_at": expires_at.isoformat() if expires_at is not None else None,
        "share_role": "owner",
        "shared": False,
    }


async def load_diagram_list(user_id: int, source_channel: Optional[str] = None) -> List[Dict[str, Any]]:
    """Owned and shared library rows in display order: pinned first, then newest."""
    conditions = [Diagram.user_id == user_id, Diagram.is_deleted.is_(False)]
    if source_channel:
        conditions.append(Diagram.source_channel == source_channel)
    try:
        async with user_rls_session(user_id) as db:
            result = await db.execute(
                select(
                    Diagram.id,
                    Diagram.title,
                    Diagram.diagram_type,
                    Diagram.thumbnail,
                    Diagram.updated_at,
                    Diagram.is_pinned,
                    Diagram.folder_id,
                    Diagram.source_channel,
                    Diagram.workshop_code,
                    Diagram.workshop_expires_at,
                )
                .where(*conditions)
                .order_by(desc(Diagram.is_pinned), desc(Diagram.updated_at))
            )
            items = [_list_item(row) for row in result.all()]
            await annotate_library_shares(db, user_id, items, source_channel)
    except DATABASE_ERRORS as exc:
        logger.error("[DiagramCache] Database list load failed: %s", exc)
        return []
    items.sort(key=lambda x: (x.get("is_pinned", False), x.get("updated_at", "") or ""), reverse=True)
    return items


def list_key(user_id: int) -> str:
    """Redis key of the user's cached library list."""
    return USER_LIST_KEY.format(user_id=user_id)


def _generation_key(user_id: int) -> str:
    return USER_LIST_GEN_KEY.format(user_id=user_id)


def queue_list_invalidation(pipe: Any, user_id: int) -> None:
    """Queue the list delete plus a fresh generation token on ``pipe``.

    The token is random, so a reader that sampled an earlier one can never match it.
    """
    pipe.delete(list_key(user_id))
    pipe.set(_generation_key(user_id), uuid.uuid4().hex, ex=_GENERATION_TTL)


async def list_generation(redis: Any, user_id: int) -> Optional[str]:
    """Generation to pass to ``fill_list_cache``; None when Redis cannot be read."""
    try:
        raw = await redis.get(_generation_key(user_id))
    except REDIS_ERRORS as exc:
        logger.warning("[DiagramCache] Redis list generation read failed: %s", exc)
        return None
    if raw is None:
        return ""
    return raw.decode() if isinstance(raw, bytes) else str(raw)


async def read_cached_list(redis: Any, user_id: int) -> Optional[List[Dict[str, Any]]]:
    """The cached list, or None on a miss. A list cached in an older shape is deleted."""
    key = list_key(user_id)
    try:
        cached = await redis.get(key)
        if not cached:
            return None
        items = json.loads(cached).get("items", [])
        if items_missing_share_role(items) or list_items_missing_source_channel_field(items):
            await redis.delete(key)
            return None
        return items
    except REDIS_ERRORS as exc:
        logger.warning("[DiagramCache] Redis list cache read failed: %s", exc)
        return None


async def fill_list_cache(redis: Any, user_id: int, items: List[Dict[str, Any]], generation: Optional[str]) -> bool:
    """Cache-aside fill, skipped when the list was invalidated after ``generation`` was read.

    True when the list was written.
    """
    if generation is None:
        return False
    if _ScriptHolder.client is not redis:
        _ScriptHolder.script = redis.register_script(_FILL_IF_GENERATION_LUA)
        _ScriptHolder.client = redis
    payload = orjson.dumps({"items": items, "total": len(items)})
    try:
        written = await _ScriptHolder.script(
            keys=[list_key(user_id), _generation_key(user_id)],
            args=[generation, payload, CACHE_TTL],
        )
    except REDIS_ERRORS as exc:
        logger.warning("[DiagramCache] Redis list cache write failed: %s", exc)
        return False
    return bool(written)


def paginate_diagram_list(
    items: List[Dict[str, Any]],
    page: int,
    page_size: int,
    diagram_cap: Optional[int],
) -> Dict[str, Any]:
    """Slice an already-filtered, already-sorted list."""
    total = len(items)
    offset = (page - 1) * page_size
    paginated = items[offset : offset + page_size]
    return {
        "diagrams": paginated,
        "total": total,
        "page": page,
        "page_size": page_size,
        "has_more": offset + len(paginated) < total,
        "max_diagrams": diagram_cap,
    }
