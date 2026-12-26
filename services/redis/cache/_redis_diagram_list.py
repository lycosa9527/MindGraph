"""Library list for the diagram cache: PostgreSQL load, Redis list cache, pagination.

Lists and diagram details share a per-user generation. Every invalidation
replaces it, so even a reader racing a delete cannot put the old data back.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import uuid
from typing import Any, Dict, List, Optional

import orjson
from sqlalchemy import select

from models.domain.diagrams import Diagram
from services.diagram.learning_sheet_flag import list_items_missing_learning_sheet_field
from services.diagram.library_saved_flag import list_items_missing_library_saved_field
from services.diagram.source_channel import list_items_missing_source_channel_field
from services.diagram_shares.access import annotate_library_shares, items_missing_share_role
from services.redis import keys as _keys
from services.redis.cache._redis_diagram_cache_helpers import CACHE_TTL, USER_LIST_KEY
from services.utils.error_types import DATABASE_ERRORS, REDIS_ERRORS
from utils.db.session_open import user_rls_session

logger = logging.getLogger(__name__)

USER_LIST_GEN_KEY = _keys.DIAGRAMS_USER_LIST_GEN
# Expiry or eviction is a generation mismatch, never permission to refill.
_GENERATION_TTL = CACHE_TTL * 2

_FILL_IF_GENERATION_LUA = """
if redis.call('GET', KEYS[2]) ~= ARGV[1] then
  return 0
end
if redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3], 'NX') then
  return 1
end
return 0
"""


_FILL_DETAIL_LUA = """
local current = redis.call('GET', KEYS[2])
if KEYS[3] then
  -- A committed save must invalidate even if another writer won the race.
  redis.call('DEL', KEYS[1], KEYS[3])
  redis.call('SET', KEYS[2], ARGV[4], 'EX', ARGV[5])
end
if current ~= ARGV[1] then
  return 0
end
if redis.call('JSON.SET', KEYS[1], '$', ARGV[2], 'NX') then
  return redis.call('EXPIRE', KEYS[1], ARGV[3])
end
return 0
"""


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
        "library_saved_at": (row.library_saved_at.isoformat() if row.library_saved_at is not None else None),
        "is_learning_sheet": row.learning_sheet_flag is True or row.learning_sheet_camel is True,
        "source_channel": row.source_channel,
        "workshop_code": row.workshop_code or None,
        "workshop_expires_at": expires_at.isoformat() if expires_at is not None else None,
        "share_role": "owner",
        "shared": False,
    }


async def load_diagram_list_result(
    user_id: int, source_channel: Optional[str] = None
) -> tuple[Optional[List[Dict[str, Any]]], bool]:
    """Owned and shared library rows.

    The second value is False when the owned rows loaded but share annotation
    failed. Callers may still show those owned rows, and must not cache them.
    """
    conditions = [Diagram.user_id == user_id, Diagram.is_deleted.is_(False)]
    if source_channel:
        conditions.append(Diagram.source_channel == source_channel)
    cacheable = True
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
                    Diagram.library_saved_at,
                    Diagram.source_channel,
                    Diagram.workshop_code,
                    Diagram.workshop_expires_at,
                    Diagram.spec["is_learning_sheet"].as_boolean().label("learning_sheet_flag"),
                    Diagram.spec["isLearningSheet"].as_boolean().label("learning_sheet_camel"),
                ).where(*conditions)
            )
            items = [_list_item(row) for row in result.all()]
            try:
                await annotate_library_shares(db, user_id, items, source_channel)
            except DATABASE_ERRORS as exc:
                # Owned rows are already loaded. A share lookup failure must not
                # turn the library into an empty list, and must not cache a list
                # that is missing shared diagrams.
                logger.warning("[DiagramCache] Share annotate skipped user=%s: %s", user_id, exc)
                await db.rollback()
                cacheable = False
                for item in items:
                    item["share_role"] = "owner"
                    item["shared"] = False
    except DATABASE_ERRORS as exc:
        logger.error("[DiagramCache] Database list load failed: %s", exc)
        return None, False
    items.sort(key=lambda x: (x.get("is_pinned", False), x.get("updated_at", "") or ""), reverse=True)
    return items, cacheable


async def load_diagram_list(user_id: int, source_channel: Optional[str] = None) -> Optional[List[Dict[str, Any]]]:
    """Owned and shared library rows, or None on failure (never cache a failed read)."""
    items, _cacheable = await load_diagram_list_result(user_id, source_channel)
    return items


def list_key(user_id: int) -> str:
    """Redis key of the user's cached library list."""
    return USER_LIST_KEY.format(user_id=user_id)


def _generation_key(user_id: int) -> str:
    return USER_LIST_GEN_KEY.format(user_id=user_id)


async def invalidate_cache(redis: Any, user_id: int, detail_keys: list[str]) -> None:
    """Drop list and details together, fencing any in-flight fills."""
    generation_key = _generation_key(user_id)
    library_key = list_key(user_id)
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.delete(library_key, *detail_keys)
            pipe.set(generation_key, uuid.uuid4().hex, ex=_GENERATION_TTL)
            await pipe.execute()
    except REDIS_ERRORS as exc:
        # A single DEL still fences readers if the transaction failed (e.g. OOM):
        # an absent generation will never match their pre-query token.
        logger.warning("[DiagramCache] Retrying invalidation user=%s: %s", user_id, exc)
        try:
            await redis.delete(generation_key, library_key, *detail_keys)
        except REDIS_ERRORS as retry_exc:
            logger.warning("[DiagramCache] Invalidation failed user=%s: %s", user_id, retry_exc)


async def cache_generation(redis: Any, user_id: int) -> Optional[str]:
    """Sample before SQL. Never treat an evicted generation as a matching token."""
    key = _generation_key(user_id)
    try:
        raw = await redis.get(key)
        if raw is None:
            token = uuid.uuid4().hex
            return token if await redis.set(key, token, nx=True, ex=_GENERATION_TTL) else None
        return raw.decode() if isinstance(raw, bytes) else str(raw)
    except REDIS_ERRORS as exc:
        logger.warning("[DiagramCache] Redis generation read failed: %s", exc)
        return None


async def fill_detail_cache(
    redis: Any,
    user_id: int,
    key: str,
    diagram: Dict[str, Any],
    generation: str,
    *,
    committed: bool = False,
) -> None:
    """Fence a detail fill and set its TTL atomically; saves also rotate the fence."""
    keys = [key, _generation_key(user_id)]
    args: list[Any] = [generation, orjson.dumps(diagram), CACHE_TTL]
    if committed:
        keys.append(list_key(user_id))
        args.extend((uuid.uuid4().hex, _GENERATION_TTL))
    script = redis.register_script(_FILL_DETAIL_LUA)
    await script(keys=keys, args=args)


async def read_cached_list(redis: Any, user_id: int) -> Optional[List[Dict[str, Any]]]:
    """The cached list, or None on a miss. A list cached in an older shape is deleted."""
    key = list_key(user_id)
    try:
        cached = await redis.get(key)
        if cached is None:
            return None
        try:
            payload = orjson.loads(cached)
        except orjson.JSONDecodeError:
            payload = None
        items = payload.get("items") if isinstance(payload, dict) else None
        if (
            not isinstance(items, list)
            or items_missing_share_role(items)
            or list_items_missing_source_channel_field(items)
            or list_items_missing_learning_sheet_field(items)
            or list_items_missing_library_saved_field(items)
            or any(not {"id", "title", "diagram_type"}.issubset(item) for item in items)
        ):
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
    try:
        script = redis.register_script(_FILL_IF_GENERATION_LUA)
        payload = orjson.dumps({"items": items, "total": len(items)})
        written = await script(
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
