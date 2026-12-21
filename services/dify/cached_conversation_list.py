"""
Cache-aside conversation list for MindMate history.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from services.dify.unified_conversation_support import UnifiedConversation
from services.dify.unified_conversations import (
    list_unified_conversations,
    load_unified_conversation_catalog,
    page_unified_conversations,
)
from services.redis.cache.redis_cache_stampede import with_stampede_lock
from services.redis.cache.redis_dify_conversation_list_cache import (
    conversation_list_cache_enabled,
    conversation_list_cache_key,
    get_cached_conversation_list,
    read_conversation_list_cache_generation,
    set_cached_conversation_list,
)
from services.redis.redis_client import is_redis_available

_CATALOG_LOCK_TTL_S = 180
_CATALOG_WAIT_TIMEOUT_S = 15.0


async def _load_and_store_catalog(db: AsyncSession, user: User) -> List[UnifiedConversation]:
    """Fetch the Dify catalog and write it to Redis if the generation is unchanged."""
    user_id = int(user.id)
    generation = await read_conversation_list_cache_generation(user_id)
    rows = await load_unified_conversation_catalog(db, user)
    await set_cached_conversation_list(user_id, rows, generation=generation)
    return rows


async def list_cached_unified_conversations(
    db: AsyncSession,
    user: User,
    *,
    limit: int = 20,
    last_id: Optional[str] = None,
) -> Tuple[List[UnifiedConversation], bool]:
    """
    List conversations, serving the merged catalog from Redis when it is warm.

    Redis-down and TTL 0 keep the original per-page Dify walk.
    """
    if not conversation_list_cache_enabled() or not is_redis_available():
        return await list_unified_conversations(db, user, limit=limit, last_id=last_id)

    user_id = int(user.id)
    cached = await get_cached_conversation_list(user_id)
    if cached is not None:
        return page_unified_conversations(cached, limit=limit, last_id=last_id)

    cache_key = conversation_list_cache_key(user_id)

    async def _loader() -> List[UnifiedConversation]:
        warmed = await get_cached_conversation_list(user_id)
        if warmed is not None:
            return warmed
        return await _load_and_store_catalog(db, user)

    async def _reader() -> Optional[List[UnifiedConversation]]:
        return await get_cached_conversation_list(user_id)

    rows = await with_stampede_lock(
        cache_key,
        _loader,
        cache_reader=_reader,
        lock_ttl=_CATALOG_LOCK_TTL_S,
        wait_timeout=_CATALOG_WAIT_TIMEOUT_S,
    )
    if rows is None:
        rows = await _load_and_store_catalog(db, user)
    return page_unified_conversations(rows, limit=limit, last_id=last_id)
