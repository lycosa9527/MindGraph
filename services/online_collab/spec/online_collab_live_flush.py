"""Debounced + max-interval flush of Redis live spec to Postgres.

Multi-worker dedup: a Redis NX key (workshop:live_flush_pending:{code}) ensures
only one worker schedules the local asyncio debounce task for a given session.
The first worker to acquire the NX key becomes the designated flusher; all
others skip scheduling until the timer fires and releases its lease.

Flush interval is kept short (<=10 s) to minimise the data-loss window if Redis
evicts the live_spec key under memory pressure.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import time

from redis.exceptions import RedisError

from services.online_collab.redis.online_collab_redis_keys import (
    live_flush_pending_key,
    live_last_db_flush_key,
)
from services.online_collab.redis.online_collab_redis_locks import acquire_nx_lock, release_nx_lock
from services.online_collab.spec.online_collab_live_spec_ops import flush_live_spec_to_db
from services.redis.redis_async_client import get_async_redis

logger = logging.getLogger(__name__)

LIVE_FLUSH_DEBOUNCE_SEC = 8.0
LIVE_FLUSH_MAX_INTERVAL_SEC = 10.0

_pending: set[asyncio.Task[None]] = set()


async def cancel_all_pending_live_spec_db_flushes() -> None:
    """
    Cancel in-process debounced flush tasks (best-effort).

    Called during application shutdown so a follow-up full flush scan does not
    race with timers spawned by the same process.
    """
    tasks = tuple(_pending)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def schedule_live_spec_db_flush(code: str, diagram_id: str) -> None:
    """
    After each live-spec mutation: flush immediately if max interval elapsed,
    else schedule a timer if none is pending.

    A Redis NX key prevents multiple Uvicorn workers from each running their
    own debounce task for the same session — only the first worker to acquire
    the key schedules the local asyncio task.
    """
    redis = get_async_redis()
    if not redis:
        return

    try:
        raw = await redis.get(live_last_db_flush_key(code))
    except (RedisError, OSError, RuntimeError, TypeError) as exc:
        logger.debug("[LiveSpec] flush last-ts read failed code=%s: %s", code, exc)
        raw = None
    last_ts = 0.0
    if raw is not None:
        try:
            last_ts = float(raw)
        except (TypeError, ValueError):
            last_ts = 0.0
    now = time.time()
    if now - last_ts >= LIVE_FLUSH_MAX_INTERVAL_SEC and await flush_live_spec_to_db(code, diagram_id):
        return

    pending_key = live_flush_pending_key(code)
    token = await acquire_nx_lock(redis, pending_key, int(LIVE_FLUSH_DEBOUNCE_SEC) + 2)
    if not token:
        return

    async def _run() -> None:
        try:
            await asyncio.sleep(LIVE_FLUSH_DEBOUNCE_SEC)
        finally:
            # Release before the snapshot read. Edits during commit must be
            # able to schedule a successor without cancelling this transaction.
            await release_nx_lock(redis, pending_key, token)
        if not await flush_live_spec_to_db(code, diagram_id):
            await asyncio.sleep(1)
            await flush_live_spec_to_db(code, diagram_id)

    def _cleanup(task: asyncio.Task[None]) -> None:
        _pending.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            logger.warning("[LiveSpec] debounced flush failed code=%s: %s", code, error)

    task = asyncio.create_task(_run(), name=f"live_flush:{code}")
    _pending.add(task)
    task.add_done_callback(_cleanup)
