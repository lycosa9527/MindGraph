"""
Redis keys for MindMate collab sessions.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Iterable, List

from services.auth.expert_live_scope import parse_bound_org_label, session_registry_org_ids

MINDMATE_COLLAB_REDIS_PREFIX = "mindmate_seminar"
MINDMATE_COLLAB_FANOUT_ROOM_PREFIX = "mms:"


def normalize_collab_code(code: str) -> str:
    """Uppercase and strip workshop-style code."""
    return (code or "").strip().upper()


def fanout_room_key(code: str) -> str:
    """Namespace fanout/registry keys away from canvas workshop codes."""
    return f"{MINDMATE_COLLAB_FANOUT_ROOM_PREFIX}{normalize_collab_code(code)}"


def session_meta_key(code: str) -> str:
    """Redis HASH key for room metadata."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:sessionmeta:{normalize_collab_code(code)}"


def participants_key(code: str) -> str:
    """Redis HASH key for active participant user ids."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:participants:{normalize_collab_code(code)}"


def code_to_session_key(code: str) -> str:
    """Redis STRING mapping room code to session UUID."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:code_to_session:{normalize_collab_code(code)}"


def registry_org_key(org_id: int) -> str:
    """Redis SET of live room codes for one organization."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:registry:org:{org_id}"


def registry_global_org_key() -> str:
    """Redis SET of live org-scoped rooms without organization_id."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:registry:org:global"


def registry_network_key() -> str:
    """Redis SET of live network-visible room codes."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:registry:network"


def idle_scores_key() -> str:
    """Redis ZSET of room codes scored by last activity unix time."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:idle_scores"


def closing_key(code: str) -> str:
    """Redis marker while a room is tearing down."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:closing:{normalize_collab_code(code)}"


def face_chat_lock_key(code: str) -> str:
    """Redis lock so one seminar has one live face-to-face recorder."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:face_chat:{normalize_collab_code(code)}"


def face_chat_preview_key(code: str) -> str:
    """Latest face-to-face transcript text fanned out to the room."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:face_chat_preview:{normalize_collab_code(code)}"


def face_chat_lock_scan_pattern() -> str:
    """SCAN match for every seminar's face-to-face recorder lock."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:face_chat:*"


def face_chat_preview_scan_pattern() -> str:
    """SCAN match for every seminar's shared face-to-face transcript."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:face_chat_preview:*"


def face_chat_sweep_key() -> str:
    """Short lock so one worker clears orphaned recorders after a restart."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:face_chat_sweep"


def dify_stream_lock_key(code: str) -> str:
    """Redis lock key for single-writer Dify streaming."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:dify_stream:{normalize_collab_code(code)}"


def dify_stream_abort_key(code: str) -> str:
    """Redis marker requesting cooperative abort of an in-flight Dify stream."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:dify_abort:{normalize_collab_code(code)}"


def start_lock_key(user_id: int) -> str:
    """Redis lock key while a user starts a room."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:start_lock:{user_id}"


def join_resume_key(token: str) -> str:
    """Redis STRING for one-time WebSocket join resume claims."""
    return f"{MINDMATE_COLLAB_REDIS_PREFIX}:ws:jresume:{token}"


def purge_session_redis_keys(_redis: Any, code: str, org_id: int | None, visibility: str) -> List[str]:
    """Delete Redis keys for one room (sync helper; caller runs in async context)."""
    norm = normalize_collab_code(code)
    keys: List[str] = [
        session_meta_key(norm),
        participants_key(norm),
        code_to_session_key(norm),
        closing_key(norm),
        dify_stream_lock_key(norm),
        dify_stream_abort_key(norm),
    ]
    if org_id is not None:
        keys.append(registry_org_key(org_id))
    else:
        keys.append(registry_global_org_key())
    if visibility == "network":
        keys.append(registry_network_key())
    return keys


async def async_purge_session_redis_keys(
    redis: Any,
    code: str,
    org_id: int | None,
    visibility: str,
) -> None:
    """Remove session keys and registry membership."""
    norm = normalize_collab_code(code)
    pipe = redis.pipeline()
    for key in purge_session_redis_keys(redis, norm, org_id, visibility):
        if key.startswith(f"{MINDMATE_COLLAB_REDIS_PREFIX}:registry:"):
            continue
        pipe.delete(key)
    pipe.zrem(idle_scores_key(), norm)
    bound_ids = await _bound_org_ids_from_meta(redis, norm)
    if org_id is not None:
        pipe.srem(registry_org_key(org_id), norm)
    pipe.srem(registry_global_org_key(), norm)
    for school_id in bound_ids:
        pipe.srem(registry_org_key(school_id), norm)
    if visibility == "network":
        pipe.srem(registry_network_key(), norm)
    await pipe.execute()


async def _bound_org_ids_from_meta(redis: Any, code: str) -> list[int]:
    """Read bound school ids stored on the room hash. Missing meta yields none."""
    try:
        meta = await redis.hgetall(session_meta_key(code)) or {}
    except (AttributeError, OSError, RuntimeError, TypeError):
        return []
    raw = meta.get(b"bound_org_ids")
    if raw is None:
        raw = meta.get("bound_org_ids")
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", errors="replace")
    return parse_bound_org_label(str(raw or ""))


def registry_keys_for_visibility(
    org_id: int | None,
    visibility: str,
    bound_org_ids: list[int] | None = None,
) -> Iterable[str]:
    """Yield registry SET keys that must track one room code.

    A room with no school stays on the global registry (org-less admin hosts).
    Bound schools are listed on their own registries instead of that global set.
    """
    if visibility == "network":
        yield registry_network_key()
        return
    org_ids = session_registry_org_ids(org_id, bound_org_ids or [])
    if not org_ids:
        yield registry_global_org_key()
        return
    for school_id in org_ids:
        yield registry_org_key(school_id)
