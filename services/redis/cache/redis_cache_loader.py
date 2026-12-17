"""Best-effort startup preload of user and organization hashes from PostgreSQL.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import os
from collections.abc import Awaitable, Callable

from redis.asyncio.lock import Lock
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from models.domain.auth import Organization, User
from services.redis import keys
from services.redis.cache.redis_org_cache import get_org_cache
from services.redis.cache.redis_user_cache import get_user_cache
from services.redis.redis_async_client import get_async_redis
from services.redis.redis_client import is_redis_available
from services.utils.error_types import REDIS_ERRORS
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

_BATCH_SIZE = max(1, min(int(os.getenv("CACHE_LOADER_BATCH_SIZE", "500")), 2000))


async def _warm_table[T: (User, Organization)](
    model: type[T],
    write_batch: Callable[[list[T]], Awaitable[int]],
    lock: Lock,
) -> int:
    """Keyset-page the table, returning each PG connection before any Redis I/O."""
    loaded = 0
    last_id = 0
    while True:
        async with system_rls_session() as db:
            result = await db.execute(select(model).where(model.id > last_id).order_by(model.id).limit(_BATCH_SIZE))
            batch = list(result.scalars())
        if not batch:
            return loaded

        # Reacquisition checks ownership atomically. Losing the lease or a
        # Redis outage stops the scan, never a per-row retry storm.
        await lock.reacquire()
        count = await write_batch(batch)
        if count != len(batch):
            raise RuntimeError(f"Only {count} of {len(batch)} {model.__name__} hashes processed")
        loaded += count
        if len(batch) < _BATCH_SIZE:
            return loaded
        last_id = batch[-1].id


async def reload_cache_from_database() -> bool:
    """Warm missing entries once per concurrent startup; fall back to on-demand loads."""
    if not is_redis_available():
        return False
    try:
        client = get_async_redis()
        if client is None:
            return False
        lock = client.lock(keys.CACHE_LOADER_LOCK, timeout=keys.TTL_CACHE_LOADER_LOCK, blocking=False)
        if not await lock.acquire():
            logger.debug("[CacheLoader] Another worker is warming the cache")
            return True
        try:
            users = await _warm_table(User, get_user_cache().bulk_cache_users, lock)
            orgs = await _warm_table(Organization, get_org_cache().bulk_cache_orgs, lock)
            logger.info("[CacheLoader] Processed %d users and %d organizations", users, orgs)
            return True
        finally:
            await lock.release()
    except (*REDIS_ERRORS, SQLAlchemyError) as exc:
        logger.warning("[CacheLoader] Preload stopped; using on-demand reads: %s", exc)
        return False
