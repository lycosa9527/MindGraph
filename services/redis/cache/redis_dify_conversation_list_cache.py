"""
Redis cache for the merged MindMate conversation list.

The sidebar, library, and Chrome extension all read this catalog. Redis holds
the newest-first rows for a short TTL so those reads do not fan out to Dify on
every page load. Mutations replace a generation token and delete the key so an
in-flight fill cannot put the old catalog back.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, List, Optional

import orjson

from services.dify.unified_conversation_support import UnifiedConversation
from services.redis import keys as _keys
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import is_redis_available
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

_FILL_IF_GENERATION_LUA = """
if redis.call('GET', KEYS[2]) ~= ARGV[1] then
  return 0
end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
return 1
"""


def conversation_list_cache_key(user_id: int) -> str:
    """Redis key for one account's merged conversation catalog."""
    return _keys.DIFY_CONVERSATION_LIST.format(user_id=int(user_id))


def conversation_list_generation_key(user_id: int) -> str:
    """Redis key for the catalog generation token."""
    return _keys.DIFY_CONVERSATION_LIST_GEN.format(user_id=int(user_id))


def conversation_list_cache_enabled() -> bool:
    """Whether conversation-list caching is configured on."""
    return _keys.TTL_DIFY_CONVERSATION_LIST > 0


def _decode_token(raw: Any) -> Optional[str]:
    """Normalize a Redis generation token to text."""
    if raw is None:
        return None
    if isinstance(raw, bytes):
        return raw.decode()
    text = str(raw).strip()
    return text or None


def _row_from_payload(item: Any) -> Optional[UnifiedConversation]:
    """Parse one cached catalog row."""
    if not isinstance(item, dict):
        return None
    conv_id = str(item.get("id") or "").strip()
    if not conv_id:
        return None
    mindbot_raw = item.get("mindbot_config_id")
    mindbot_config_id = int(mindbot_raw) if isinstance(mindbot_raw, int) and mindbot_raw >= 1 else None
    server_raw = item.get("server")
    server = int(server_raw) if isinstance(server_raw, int) and server_raw >= 1 else 1
    created = int(item.get("created_at") or 0)
    updated = int(item.get("updated_at") or created)
    return UnifiedConversation(
        id=conv_id,
        name=str(item.get("name") or ""),
        created_at=created,
        updated_at=updated,
        channel=str(item.get("channel") or "web"),
        dify_user=str(item.get("dify_user") or ""),
        server=server,
        mindbot_config_id=mindbot_config_id,
    )


def _payload_from_row(row: UnifiedConversation) -> dict[str, Any]:
    """Serialize one catalog row for Redis."""
    return {
        "id": row.id,
        "name": row.name,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "channel": row.channel,
        "dify_user": row.dify_user,
        "server": row.server,
        "mindbot_config_id": row.mindbot_config_id,
    }


async def read_conversation_list_cache_generation(user_id: int) -> Optional[str]:
    """Sample the generation token before a Dify catalog fill."""
    if not conversation_list_cache_enabled() or not is_redis_available():
        return None
    redis = get_async_redis()
    if not redis:
        return None
    key = conversation_list_generation_key(user_id)
    try:
        token = _decode_token(await redis.get(key))
        if token is not None:
            return token
        token = uuid.uuid4().hex
        created = await redis.set(key, token, nx=True, ex=_keys.TTL_DIFY_CONVERSATION_LIST_GEN)
        if created:
            return token
        return _decode_token(await redis.get(key))
    except REDIS_ERRORS as exc:
        logger.warning("[DifyConversationListCache] generation read failed user=%s: %s", user_id, exc)
        return None


async def get_cached_conversation_list(user_id: int) -> Optional[List[UnifiedConversation]]:
    """Return the cached catalog, or ``None`` on miss / Redis failure."""
    if not conversation_list_cache_enabled() or not is_redis_available():
        return None
    redis = get_async_redis()
    if not redis:
        return None
    key = conversation_list_cache_key(user_id)
    try:
        raw = await redis.get(key)
    except REDIS_ERRORS as exc:
        logger.warning("[DifyConversationListCache] get failed user=%s: %s", user_id, exc)
        return None
    if not raw:
        return None
    try:
        payload = orjson.loads(raw)
    except orjson.JSONDecodeError:
        await _drop_corrupt_catalog(redis, key, user_id)
        return None
    if not isinstance(payload, list):
        await _drop_corrupt_catalog(redis, key, user_id)
        return None
    rows: List[UnifiedConversation] = []
    for item in payload:
        row = _row_from_payload(item)
        if row is None:
            await _drop_corrupt_catalog(redis, key, user_id)
            return None
        rows.append(row)
    return rows


async def _drop_corrupt_catalog(redis: Any, key: str, user_id: int) -> None:
    """Delete a catalog payload that cannot be trusted as a hit."""
    try:
        await redis.delete(key)
    except REDIS_ERRORS as exc:
        logger.warning("[DifyConversationListCache] corrupt drop failed user=%s: %s", user_id, exc)


async def set_cached_conversation_list(
    user_id: int,
    rows: List[UnifiedConversation],
    *,
    generation: Optional[str] = None,
) -> None:
    """Store the merged catalog when the sampled generation is still current."""
    if not conversation_list_cache_enabled() or not is_redis_available():
        return
    redis = get_async_redis()
    if not redis:
        return
    payload = orjson.dumps([_payload_from_row(row) for row in rows])
    list_key = conversation_list_cache_key(user_id)
    try:
        if generation is None:
            await redis.set(list_key, payload, ex=_keys.TTL_DIFY_CONVERSATION_LIST)
            return
        await redis.eval(
            _FILL_IF_GENERATION_LUA,
            2,
            list_key,
            conversation_list_generation_key(user_id),
            generation,
            payload,
            _keys.TTL_DIFY_CONVERSATION_LIST,
        )
    except REDIS_ERRORS as exc:
        logger.warning("[DifyConversationListCache] set failed user=%s: %s", user_id, exc)


async def invalidate_conversation_list_cache(user_id: Optional[int]) -> None:
    """Drop the cached catalog and fence in-flight fills."""
    if user_id is None:
        return
    uid = int(user_id)
    if uid <= 0 or not is_redis_available():
        return
    redis = get_async_redis()
    if not redis:
        return
    list_key = conversation_list_cache_key(uid)
    generation_key = conversation_list_generation_key(uid)
    try:
        await redis.delete(list_key)
        await redis.set(
            generation_key,
            uuid.uuid4().hex,
            ex=_keys.TTL_DIFY_CONVERSATION_LIST_GEN,
        )
    except REDIS_ERRORS as exc:
        logger.warning("[DifyConversationListCache] invalidate failed user=%s: %s", uid, exc)
        try:
            await redis.delete(generation_key, list_key)
        except REDIS_ERRORS as retry_exc:
            logger.warning(
                "[DifyConversationListCache] invalidation retry failed user=%s: %s",
                uid,
                retry_exc,
            )
