"""Persist Redis live workshop spec snapshots to Postgres.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any, Dict

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy import text as sql_text
from sqlalchemy.exc import SQLAlchemyError

from models.domain.diagrams import Diagram
from services.monitoring.error_reporting import record_exception
from services.online_collab.common.online_collab_json_offload import dumps_maybe_offload
from services.online_collab.db.online_collab_stmt_cache import STMT_DIAGRAM_UPDATE_SPEC
from services.online_collab.redis.online_collab_redis_keys import (
    code_to_diagram_key,
    live_changed_keys_key,
    live_last_db_flush_key,
    live_spec_key,
    snapshot_seq_key,
)
from services.online_collab.redis.redis8_features import tdigest_record_latency
from services.online_collab.spec.online_collab_live_spec import spec_for_snapshot
from services.online_collab.spec.online_collab_live_spec_json import parse_json_get_bulk
from services.online_collab.spec.online_collab_partial_jsonb import (
    PARTIAL_JSONB_FLUSH_KEYS,
    build_partial_jsonb_flush_statement,
)
from services.redis.cache.redis_diagram_cache import get_diagram_cache
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from services.utils.infra_outage_log import (
    is_transient_connect_error,
    log_database_loop_failure,
    log_transient_recovery,
)
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

_FLUSH_TS_FALLBACK_TTL_SEC = 86400
_FLUSH_TS_MIN_TTL_SEC = 60
_FLUSH_OUTAGE_KEY = "livespec.flush"


async def flush_live_spec_to_db(code: str, diagram_id: str) -> bool:
    """
    Persist pending edits to ``Diagram.spec``. Clean snapshots are a successful no-op.

    Uses PG transaction-scoped advisory lock (``pg_try_advisory_xact_lock``)
    keyed by ``hashtext('flush:' || diagram_id)`` so concurrent debounced and
    explicit-stop flushes cannot clobber each other's write. The lock is
    released automatically on commit/rollback. Cache maintenance runs after commit.
    """
    started = time.perf_counter()
    result = await _flush_live_spec_to_db_impl(code, diagram_id)
    asyncio.create_task(tdigest_record_latency("flush", (time.perf_counter() - started) * 1000.0))
    return result


@dataclass
class _FlushReceipt:
    """Metadata captured under the PG lock; acknowledge only after commit."""

    owner_id: int | None = None
    sequence: str | bytes | None = None


_ACK_COMMITTED = """
if redis.call('GET', KEYS[1]) == ARGV[1] and redis.call('GET', KEYS[2]) == ARGV[2] then
    return redis.call('DEL', KEYS[3])
end
return 0
"""


async def _after_commit(redis: Any, code: str, diagram_id: str, receipt: _FlushReceipt) -> None:
    """A newer edit retains the entire dirty set, including changes to the same field."""
    if receipt.owner_id is None:
        return
    try:
        if receipt.sequence is not None:
            await redis.eval(
                _ACK_COMMITTED,
                3,
                code_to_diagram_key(code),
                snapshot_seq_key(code),
                live_changed_keys_key(code),
                diagram_id,
                receipt.sequence,
            )
        await mark_live_spec_db_flushed(redis, code)
    except (*BACKGROUND_INFRA_ERRORS, RedisError) as exc:
        logger.warning("[LiveSpec] Flush acknowledgement failed code=%s: %s", code, exc)
    try:
        await get_diagram_cache().invalidate_diagram_for_owner_and_grantees(receipt.owner_id, diagram_id)
    except (*BACKGROUND_INFRA_ERRORS, RedisError) as exc:
        logger.warning("[LiveSpec] Diagram cache invalidation failed diagram=%s: %s", diagram_id, exc)


async def mark_live_spec_db_flushed(redis: Any, code: str) -> None:
    """Record the successful DB flush timestamp with the live-spec TTL."""
    try:
        live_ttl = await redis.ttl(live_spec_key(code))
    except (RedisError, OSError, RuntimeError, TypeError):
        live_ttl = None
    if not isinstance(live_ttl, int) or live_ttl <= 0:
        live_ttl = _FLUSH_TS_FALLBACK_TTL_SEC
    await redis.set(
        live_last_db_flush_key(code),
        str(int(time.time())),
        ex=max(live_ttl, _FLUSH_TS_MIN_TTL_SEC),
    )


def bound_session_diagram_id(raw: Any) -> str:
    """Decode the diagram id stored at ``workshop code → diagram``."""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace").strip()
    if isinstance(raw, str):
        return raw.strip()
    return ""


async def session_bound_diagram_id(redis: Any, code: str) -> str | None:
    """Diagram id for this code.

    ``None`` means the binding is gone. An empty string means the lookup failed
    and the caller must not write.
    """
    try:
        raw = await redis.get(code_to_diagram_key(code))
    except (RedisError, OSError, RuntimeError, TypeError):
        return ""
    if raw is None:
        return None
    return bound_session_diagram_id(raw)


async def _flush_target_status(redis: Any, code: str, diagram_id: str) -> str:
    """``write`` when the code still owns ``diagram_id``, else ``skip`` or ``refuse``."""
    bound = await session_bound_diagram_id(redis, code)
    if bound == "":
        logger.warning("[LiveSpec] flush binding lookup failed code=%s diagram=%s", code, diagram_id)
        return "refuse"
    if bound is None:
        if await redis.exists(live_spec_key(code), live_changed_keys_key(code)):
            logger.error("[LiveSpec] Refusing to discard unbound snapshot code=%s", code)
            return "refuse"
        return "skip"
    if bound != diagram_id.strip():
        logger.warning(
            "[LiveSpec] flush refused: code %s is bound to %s, not %s",
            code,
            bound,
            diagram_id,
        )
        return "refuse"
    return "write"


async def flush_live_spec_to_db_in_session(
    db: Any,
    redis: Any,
    code: str,
    diagram_id: str,
    *,
    receipt: _FlushReceipt | None = None,
) -> bool:
    """Lock before reading Redis. Never acknowledge dirty fields in an open PG transaction."""
    if redis is None:
        return False
    target = await _flush_target_status(redis, code, diagram_id)
    if target == "skip":
        return True
    if target != "write":
        return False
    await db.execute(sql_text("SET LOCAL lock_timeout = '3000ms'"))
    lock = await db.execute(
        sql_text("SELECT pg_try_advisory_xact_lock(hashtext(:k))").bindparams(k=f"flush:{diagram_id}")
    )
    if not lock.scalar():
        return False
    owner_id = await db.scalar(
        select(Diagram.user_id)
        .where(Diagram.id == diagram_id, Diagram.workshop_code == code, ~Diagram.is_deleted)
        .with_for_update()
    )
    if owner_id is None:
        return False
    async with redis.pipeline(transaction=True) as pipe:
        pipe.get(code_to_diagram_key(code))
        pipe.get(snapshot_seq_key(code))
        pipe.smembers(live_changed_keys_key(code))
        pipe.execute_command("JSON.GET", live_spec_key(code), "$")
        bound, sequence, members, raw = await pipe.execute()
    if bound_session_diagram_id(bound) != diagram_id:
        return False
    if raw is None:
        return not members and sequence is None
    # Both mutation paths record dirty fields atomically; a seed or an
    # acknowledged snapshot is retained for readers, not a pending full save.
    if not members:
        return True
    doc = parse_json_get_bulk(raw)
    if not doc:
        logger.error("[LiveSpec] Unreadable snapshot code=%s diagram=%s", code, diagram_id)
        return False
    changed_keys = frozenset(m.decode() if isinstance(m, bytes) else str(m) for m in members)
    snapshot = spec_for_snapshot(doc)
    if changed_keys <= PARTIAL_JSONB_FLUSH_KEYS:
        updated_id = await _partial_jsonb_flush(db, diagram_id, snapshot, changed_keys)
    else:
        try:
            # Offload large dumps; CAST(:p_spec AS jsonb) parses text into an
            # object. Binding a Python str through ORM JSONB stored a scalar.
            serialised_spec = await dumps_maybe_offload(snapshot)
        except (TypeError, ValueError):
            logger.warning("[LiveSpec] flush: JSON serialize failed diagram=%s", diagram_id)
            return False
        upd_result = await db.execute(
            STMT_DIAGRAM_UPDATE_SPEC,
            {"p_id": diagram_id, "p_spec": serialised_spec},
        )
        updated_id = upd_result.scalar_one_or_none()

    if updated_id is None:
        return False
    if receipt is not None:
        receipt.owner_id = owner_id
        receipt.sequence = sequence
    return True


async def _flush_live_spec_to_db_impl(code: str, diagram_id: str) -> bool:
    """Own a DB session, flush Redis live spec, and commit the spec update."""
    redis = get_async_redis()
    if not redis:
        return False
    receipt = _FlushReceipt()
    async with system_rls_session() as db:
        try:
            if not await flush_live_spec_to_db_in_session(db, redis, code, diagram_id, receipt=receipt):
                await db.rollback()
                return False
            await db.commit()
        except (RedisError, OSError, RuntimeError, TypeError, ValueError, AttributeError, SQLAlchemyError) as exc:
            log_database_loop_failure(
                logger,
                _FLUSH_OUTAGE_KEY,
                "[LiveSpec] flush deferred; infrastructure unreachable",
                "[LiveSpec] flush failed",
                exc,
            )
            if not is_transient_connect_error(exc):
                record_exception(
                    source="collab",
                    component="LiveSpec",
                    exc=exc,
                    tags={"diagram_id": diagram_id, "code": code},
                )
            await db.rollback()
            return False
    log_transient_recovery(logger, _FLUSH_OUTAGE_KEY, "[LiveSpec] flush recovered")
    await _after_commit(redis, code, diagram_id, receipt)
    return True


async def _partial_jsonb_flush(
    db: Any,
    diagram_id: str,
    snapshot: Dict[str, Any],
    changed_keys: frozenset,
) -> Any:
    """
    Apply a partial JSONB update using ``jsonb_set`` for only the changed keys.

    Builds a nested ``jsonb_set`` expression so only the modified top-level
    keys are written over the wire — typically ``nodes`` and/or ``connections``.
    Per-key serialisation uses ``dumps_maybe_offload`` so large node/connection
    arrays (> 64 KiB) are serialised in a thread pool rather than blocking the
    event loop.
    Database errors propagate to the transaction owner for rollback.
    """
    stmt = build_partial_jsonb_flush_statement(changed_keys)
    params: Dict[str, Any] = {"diagram_id": diagram_id}
    for key in sorted(changed_keys):
        params[f"val_{key}"] = await dumps_maybe_offload(snapshot.get(key))
    result = await db.execute(stmt, params)
    return result.scalar_one_or_none()
