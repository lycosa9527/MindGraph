"""Owner and idle stop flows for online collaboration sessions.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any, Literal

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.diagrams import Diagram
from services.features.workshop_ws_broadcast import (
    broadcast_workshop_session_closing,
    broadcast_workshop_session_ended,
)
from services.online_collab.core.online_collab_manager_access import get_online_collab_manager
from services.online_collab.lifecycle.online_collab_expiry import persistence_ttl
from services.online_collab.lifecycle.online_collab_session_closing import workshop_session_closing_ttl_seconds
from services.online_collab.lifecycle.online_collab_session_fields import (
    clear_online_collab_session_by_id_returning,
)
from services.online_collab.redis.online_collab_redis_keys import (
    code_to_diagram_key,
    live_changed_keys_key,
    live_spec_key,
    session_closing_key,
    session_key,
    snapshot_seq_key,
)
from services.online_collab.redis.online_collab_redis_locks import (
    acquire_nx_lock,
    extend_nx_lock,
    release_nx_lock,
)
from services.online_collab.spec.online_collab_live_spec_ops import (
    flush_live_spec_to_db_in_session,
)
from services.redis.cache.redis_diagram_cache import get_diagram_cache
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS, REDIS_ERRORS
from utils.db.session_open import system_rls_session, user_rls_session

logger = logging.getLogger(__name__)

_POST_COMMIT_ERRORS = (*BACKGROUND_INFRA_ERRORS, RedisError)
_RETIRE_SESSION = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
local owner = redis.call('GET', KEYS[2])
if owner and owner ~= ARGV[2] then return 0 end
redis.call('EXPIRE', KEYS[1], ARGV[3])
redis.call('DEL', KEYS[3])
return 1
"""
WORKSHOP_STOP_FLUSH_MAX_ATTEMPTS = 5
_STOP_FLUSH_RETRY_INITIAL_DELAY_SEC = 0.06


async def _flush_live_spec_with_retries_for_stop(
    db: Any,
    redis: Any,
    code: str,
    diagram_id: str,
) -> bool:
    """Flush live Redis spec to Postgres; retry when another flush holds the PG lock."""
    for attempt in range(WORKSHOP_STOP_FLUSH_MAX_ATTEMPTS):
        ok = await flush_live_spec_to_db_in_session(db, redis, code, diagram_id)
        if ok:
            return True
        if attempt < WORKSHOP_STOP_FLUSH_MAX_ATTEMPTS - 1:
            delay = _STOP_FLUSH_RETRY_INITIAL_DELAY_SEC * (attempt + 1)
            await asyncio.sleep(delay)
    return False


async def _extend_room_ttl_after_flush_failure(redis: Any, code: str) -> None:
    """Keep room state around long enough for the next cleanup retry."""
    if redis is None:
        logger.error(
            "[OnlineCollabMgr] cannot extend room TTL after flush failure; Redis client missing code=%s",
            code,
        )
        return
    keys = (
        code_to_diagram_key(code),
        live_spec_key(code),
        live_changed_keys_key(code),
        snapshot_seq_key(code),
    )
    try:
        async with redis.pipeline(transaction=False) as pipe:
            for key in keys:
                pipe.expire(key, persistence_ttl(1), gt=True)
            await pipe.execute()
    except REDIS_ERRORS as exc:
        logger.error(
            "[OnlineCollabMgr] failed to extend room TTL after flush failure code=%s: %s",
            code,
            exc,
            exc_info=True,
        )


async def close_workshop(
    db: AsyncSession,
    redis: Any,
    diagram_id: str,
    code: str,
    owner_id: int,
    reason: Literal["explicit", "idle", "expired"],
) -> bool:
    """Fence mutations, save and clear the same room in one transaction, then retire Redis."""
    if not redis:
        return False
    key = session_closing_key(code)
    ttl = workshop_session_closing_ttl_seconds()
    token = await acquire_nx_lock(redis, key, ttl)
    if not token:
        return False
    committed = False
    try:
        await broadcast_workshop_session_closing(code)
        if not await _flush_live_spec_with_retries_for_stop(db, redis, code, diagram_id):
            logger.error("[OnlineCollabMgr] Keeping room after failed flush code=%s", code)
            return False
        if not await clear_online_collab_session_by_id_returning(db, diagram_id, code):
            return False
        if not await extend_nx_lock(redis, key, token, ttl):
            logger.warning("[OnlineCollabMgr] Closing lease lost code=%s", code)
            return False
        await db.commit()
        committed = True
    except (*DATABASE_ERRORS, RedisError) as exc:
        logger.exception("[OnlineCollabMgr] Stop failed code=%s: %s", code, exc)
        return False
    finally:
        if not committed:
            try:
                await db.rollback()
            finally:
                await _extend_room_ttl_after_flush_failure(redis, code)
                await release_nx_lock(redis, key, token)

    # PostgreSQL is now authoritative. A failed notification or purge must not
    # undo the save, mask it as a failed commit, or prevent cache invalidation.
    try:
        await get_diagram_cache().invalidate_diagram_for_owner_and_grantees(owner_id, diagram_id)
    except _POST_COMMIT_ERRORS as exc:
        logger.warning("[OnlineCollabMgr] Diagram invalidation failed code=%s: %s", code, exc)
    try:
        await broadcast_workshop_session_ended(code)
    except _POST_COMMIT_ERRORS as exc:
        logger.warning("[OnlineCollabMgr] End broadcast failed code=%s: %s", code, exc)
    try:
        if not await redis.eval(
            _RETIRE_SESSION, 3, key, code_to_diagram_key(code), session_key(code), token, diagram_id, ttl
        ):
            logger.warning("[OnlineCollabMgr] Skipping stale purge code=%s", code)
            return True
        if await get_online_collab_manager().destroy_session(code, reason=reason, diagram_id=diagram_id):
            await release_nx_lock(redis, key, token)
        else:
            logger.warning("[OnlineCollabMgr] Redis cleanup pending code=%s", code)
    except _POST_COMMIT_ERRORS as exc:
        logger.warning("[OnlineCollabMgr] Redis cleanup failed code=%s: %s", code, exc)
    return True


async def stop_online_collab_impl(diagram_id: str, user_id: int) -> bool:
    """Owner-initiated workshop stop; an already inactive room is a success."""
    async with user_rls_session(user_id) as db:
        try:
            row = (
                await db.execute(
                    select(Diagram.workshop_code).where(
                        Diagram.id == diagram_id,
                        Diagram.user_id == user_id,
                        ~Diagram.is_deleted,
                    )
                )
            ).one_or_none()
            if row is None:
                return False
            code = row[0]
            if not code:
                return True
            return await close_workshop(db, get_async_redis(), diagram_id, code, user_id, "explicit")
        except DATABASE_ERRORS:
            logger.exception("[OnlineCollabMgr] Owner stop failed diagram=%s", diagram_id)
            return False


async def stop_online_collab_for_room_idle_impl(
    diagram_id: str,
    expected_code: str,
    *,
    expired_before: datetime | None = None,
) -> bool:
    """Idle and scheduled stops may only retire the nominated workshop."""
    code = expected_code.strip().upper()
    async with system_rls_session() as db:
        try:
            query = select(Diagram.user_id).where(
                Diagram.id == diagram_id,
                Diagram.workshop_code == code,
                ~Diagram.is_deleted,
            )
            if expired_before is not None:
                query = query.where(Diagram.workshop_expires_at <= expired_before)
            owner_id = (await db.execute(query)).scalar_one_or_none()
            if owner_id is None:
                return False
            return await close_workshop(
                db, get_async_redis(), diagram_id, code, owner_id, "expired" if expired_before else "idle"
            )
        except DATABASE_ERRORS:
            logger.exception("[OnlineCollabMgr] Idle stop failed diagram=%s", diagram_id)
            return False
