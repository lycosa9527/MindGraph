"""
DB persistence and seeding for Redis live workshop spec (Phase 2).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Set

from redis.exceptions import RedisError

from services.infrastructure.monitoring.ws_metrics import record_ws_redisjson_failure_total
from services.online_collab.db.online_collab_stmt_cache import STMT_DIAGRAM_BY_ID
from services.online_collab.lifecycle.online_collab_expiry import persistence_ttl
from services.online_collab.redis.online_collab_client_op import CLIENT_OP_TTL_SEC, ClientOpReservation
from services.online_collab.redis.online_collab_redis_keys import (
    code_to_diagram_key,
    live_changed_keys_key,
    live_flush_pending_key,
    live_spec_key,
    participants_key,
    room_last_collab_activity_key,
    session_closing_key,
    session_key,
    snapshot_seq_key,
    tombstones_key,
)
from services.online_collab.redis.online_collab_redis_locks import fcall_spec_granular_apply
from services.online_collab.spec.online_collab_live_spec import (
    apply_live_update,
    granular_has_leftover_mindmap_ids,
    granular_needs_mindmap_identity_merge,
    read_live_spec,
    seed_live_spec_from_diagram,
)
from services.online_collab.spec.online_collab_live_spec_json import json_get_live_spec
from services.online_collab.spec.online_collab_live_spec_persist import (
    bound_session_diagram_id,
    flush_live_spec_to_db,
    flush_live_spec_to_db_in_session,
    mark_live_spec_db_flushed,
    session_bound_diagram_id,
)
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

_FLUSH_TS_MIN_TTL_SEC = 60
_TOMBSTONE_TTL_SEC = 30

__all__ = [
    "bound_session_diagram_id",
    "ensure_live_spec_seeded",
    "flush_live_spec_to_db",
    "flush_live_spec_to_db_in_session",
    "mark_live_spec_collab_activity",
    "mark_live_spec_db_flushed",
    "maybe_flush_live_spec_when_room_empty",
    "mutate_live_spec_after_ws_update",
    "session_bound_diagram_id",
]


async def _nodes_minus_tombstones(
    redis: Any,
    code: str,
    nodes: Optional[List[Any]],
) -> Optional[List[Any]]:
    """Drop granular node patches that target tombstoned (recently deleted) ids."""
    if not nodes:
        return nodes
    tk = tombstones_key(code)
    ids_ordered: List[str] = []
    seen: Set[str] = set()
    for patch in nodes:
        if not isinstance(patch, dict):
            continue
        nid = patch.get("id")
        if nid:
            sid = str(nid)
            if sid not in seen:
                seen.add(sid)
                ids_ordered.append(sid)
    if not ids_ordered:
        return nodes
    try:
        async with redis.pipeline(transaction=False) as pipe:
            for mid in ids_ordered:
                pipe.sismember(tk, mid)
            results = await pipe.execute()
    except (RedisError, OSError, TypeError, ValueError) as exc:
        logger.debug(
            "[LiveSpec] tombstone SISMEMBER batch failed code=%s: %s",
            code,
            exc,
        )
        return nodes
    tombed = {ids_ordered[i] for i, is_member in enumerate(results) if is_member}
    if not tombed:
        return nodes
    return [p for p in nodes if not (isinstance(p, dict) and str(p.get("id", "")) in tombed)]


async def ensure_live_spec_seeded(
    redis: Any,
    code: str,
    diagram_id: str,
    ttl_sec: int,
) -> Dict[str, Any]:
    """Load live spec from Redis or hydrate from ``Diagram.spec``."""
    existing = await read_live_spec(redis, code)
    if existing:
        return existing
    async with system_rls_session() as db:
        result = await db.execute(STMT_DIAGRAM_BY_ID, {"p_id": diagram_id})
        diagram = result.scalars().first()
        if not diagram or diagram.workshop_code != code:
            return {}
        return await seed_live_spec_from_diagram(redis, code, diagram, ttl_sec)


async def mutate_live_spec_after_ws_update(
    redis: Any,
    code: str,
    diagram_id: str,
    ttl_sec: int,
    spec: Optional[Any] = None,
    nodes: Optional[Any] = None,
    connections: Optional[Any] = None,
    deleted_node_ids: Optional[List[str]] = None,
    deleted_connection_ids: Optional[List[str]] = None,
    *,
    reservation: ClientOpReservation | None = None,
) -> Optional[Dict[str, Any]]:
    """
    Merge one collab update into Redis via a single transactional RedisJSON
    pipeline (JSON.MERGE / JSON.SET with explicit ``v`` write for granular
    updates, EXPIRE, changed-keys tracking, INCR snapshot_seq).

    The ``snapshot_seq`` counter is incremented inside the same ``MULTI`` as
    the spec write. The seq is returned as ``__seq__`` on the document dict
    for the caller to pop before broadcasting.
    """
    ttl_clamped = max(1, min(int(ttl_sec), 86400 * 14))
    result = await _mutate_live_spec_json(
        redis,
        code,
        diagram_id,
        ttl_clamped,
        spec,
        nodes,
        connections,
        deleted_node_ids,
        deleted_connection_ids,
        reservation,
    )
    if result is not None:
        await mark_live_spec_collab_activity(redis, code, ttl_clamped)
    return result


async def mark_live_spec_collab_activity(redis: Any, code: str, ttl_sec: int) -> None:
    """Record the latest successful Redis live-spec mutation for health alerts."""
    if redis is None:
        return
    ttl_clamped = max(_FLUSH_TS_MIN_TTL_SEC, min(int(ttl_sec), 86400 * 14))
    try:
        await redis.set(
            room_last_collab_activity_key(code),
            str(int(time.time())),
            ex=ttl_clamped,
        )
    except (RedisError, OSError, RuntimeError, TypeError) as exc:
        logger.debug(
            "[LiveSpec] collab activity timestamp write failed code=%s: %s",
            code,
            exc,
        )


async def _mutate_live_spec_json(
    redis: Any,
    code: str,
    diagram_id: str,
    ttl_clamped: int,
    spec: Optional[Any],
    nodes: Optional[Any],
    connections: Optional[Any],
    deleted_node_ids: Optional[List[str]],
    deleted_connection_ids: Optional[List[str]],
    reservation: ClientOpReservation | None,
) -> Optional[Dict[str, Any]]:
    """
    Apply one collab update to the live spec key and return the resulting doc.

    Granular updates (node/connection patches or deletions, without a full-spec
    replace) use the ``mg_spec_granular_apply_v2`` Lua FCALL as the fast path:
    each patch is merged at its JSONPath element atomically server-side, so two
    workers patching *different* nodes have zero contention.  A minimal
    ``{"v": new_v, "__seq__": new_seq}`` dict is returned on success.

    Full-spec replaces, and any call where FCALL is unavailable, fall back to
    the Python read-modify-write pipeline (JSON.MERGE / JSON.SET + MULTI/EXEC).
    """
    nodes_list = nodes if isinstance(nodes, list) else None
    conns_list = connections if isinstance(connections, list) else None
    nodes_for_merge = await _nodes_minus_tombstones(redis, code, nodes_list)

    has_deletions = bool(deleted_node_ids) or bool(deleted_connection_ids)
    is_granular = nodes_for_merge is not None or conns_list is not None or has_deletions

    current = await json_get_live_spec(redis, code)
    if current is None:
        seeded = await ensure_live_spec_seeded(redis, code, diagram_id, ttl_clamped)
        if not seeded:
            return None
        current = seeded

    # Granular fast path: single atomic FCALL — no Python read-modify-write loop.
    # Leftover invented ids, and a second UUID for the same branch, must go
    # through Python merge so identity binding can drop the extra tree.
    skip_fcall = granular_has_leftover_mindmap_ids(
        current,
        nodes_for_merge,
        conns_list,
        deleted_node_ids,
    ) or granular_needs_mindmap_identity_merge(current, nodes_for_merge)
    ttl_clamped = persistence_ttl(ttl_clamped)
    if is_granular and not skip_fcall:
        result = await fcall_spec_granular_apply(
            redis,
            code,
            ttl_clamped,
            nodes_for_merge,
            conns_list,
            deleted_node_ids,
            deleted_connection_ids,
            diagram_id,
            reservation,
        )
        if result is not None:
            new_v, new_seq = result
            return {"v": new_v, "__seq__": new_seq}
        # Only an unavailable FCALL falls through to the slow path.

    # Slow path: Python read-modify-write (full-spec replace or FCALL fallback).
    try:
        merged, _ver, changed = apply_live_update(
            current,
            spec,
            nodes_for_merge,
            conns_list,
            deleted_node_ids=deleted_node_ids,
            deleted_connection_ids=deleted_connection_ids,
        )
    except (TypeError, ValueError) as exc:
        logger.debug("[LiveSpec] merge failed code=%s: %s", code, exc)
        return None

    is_full = "__full__" in changed
    key = live_spec_key(code)
    ck_key = live_changed_keys_key(code)
    seq_key = snapshot_seq_key(code)
    tomb_key = tombstones_key(code)

    try:
        async with redis.pipeline(transaction=True) as pipe:
            binding = code_to_diagram_key(code)
            closing = session_closing_key(code)
            active = session_key(code)
            op_keys = [reservation.key] if reservation else []
            await pipe.watch(key, binding, closing, active, *op_keys)
            owner, fenced, session, *tokens = await pipe.mget(binding, closing, active, *op_keys)
            if bound_session_diagram_id(owner) != diagram_id or fenced or not session:
                return None
            if reservation and tokens[0] not in (reservation.token, reservation.token.encode()):
                return None
            # Reject stale read-modify-writes, including edits racing a final save.
            version = await pipe.execute_command("JSON.GET", key, ".v")
            if version is None or int(version) != current.get("v"):
                return None
            pipe.multi()
            if is_full:
                if not isinstance(merged.get("v"), int):
                    merged["v"] = 1
                pipe.execute_command("JSON.SET", key, "$", json.dumps(merged))
            else:
                patch = {k: merged.get(k) for k in changed}
                patch["v"] = _ver
                pipe.execute_command("JSON.MERGE", key, "$", json.dumps(patch))
            pipe.expire(key, ttl_clamped)
            if changed:
                pipe.sadd(ck_key, *changed)
            pipe.expire(ck_key, ttl_clamped)
            pipe.incr(seq_key)
            pipe.expire(seq_key, ttl_clamped)
            pipe.expire(binding, ttl_clamped, gt=True)
            if deleted_node_ids:
                tomb_ids = [str(n) for n in deleted_node_ids if n]
                if tomb_ids:
                    pipe.sadd(tomb_key, *tomb_ids)
                    pipe.expire(tomb_key, _TOMBSTONE_TTL_SEC)
            if reservation:
                pipe.set(reservation.key, reservation.consumed_token, ex=CLIENT_OP_TTL_SEC)
            results = await pipe.execute()
    except (RedisError, OSError) as exc:
        logger.warning("[LiveSpec] Redis pipeline failed code=%s: %s", code, exc)
        try:
            record_ws_redisjson_failure_total()
        except (AttributeError, TypeError, RuntimeError, OSError):
            pass
        return None

    if not results:
        return None

    seq_index = 4 if changed else 3
    if 0 <= seq_index < len(results):
        merged["__seq__"] = results[seq_index]
    else:
        merged["__seq__"] = results[-1]
    return merged


async def maybe_flush_live_spec_when_room_empty(redis: Any, code: str) -> None:
    """
    After a participant leaves: if nobody remains, persist live Redis spec to Postgres.

    Uses a short-lived NX key to deduplicate concurrent calls from multiple
    workers when all participants disconnect simultaneously — only one worker
    runs the actual DB flush.

    Independent Redis reads are issued concurrently. After acquiring the flush
    guard, participant count is rechecked so a reconnect between the first read
    and the guard does not trigger an empty-room flush for an active room.
    """
    try:
        remaining, raw_did = await asyncio.gather(
            redis.hlen(participants_key(code)),
            redis.get(code_to_diagram_key(code)),
        )
    except (RedisError, OSError, TypeError, AttributeError, RuntimeError):
        return
    if remaining != 0:
        return
    if not raw_did:
        return
    diagram_id_val = raw_did if isinstance(raw_did, str) else raw_did.decode("utf-8")

    # A reconnect must be able to schedule its own save while this guard lives.
    try:
        acquired = await redis.set(f"{live_flush_pending_key(code)}:empty", "1", nx=True, ex=15)
    except (RedisError, OSError, TypeError, AttributeError, RuntimeError):
        logger.warning("[LiveSpec] empty-room flush NX failed code=%s", code)
        acquired = False

    if not acquired:
        return

    try:
        remaining_after_guard = await redis.hlen(participants_key(code))
    except (RedisError, OSError, TypeError, AttributeError, RuntimeError) as exc:
        logger.debug("[LiveSpec] empty-room flush recheck failed code=%s: %s", code, exc)
        return
    if remaining_after_guard != 0:
        return

    await flush_live_spec_to_db(code, diagram_id_val)
