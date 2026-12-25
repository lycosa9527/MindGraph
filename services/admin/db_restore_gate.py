"""
Cluster-wide gate for a live PostgreSQL dump restore.

Admin restore and the CLI importer drop ``public`` while API workers keep
serving. This gate tells those workers to pause HTTP handlers and background
DB loops until ``pg_restore`` and Alembic finish.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import redis

from services.redis import keys as redis_keys
from services.redis.redis_client import get_redis, is_redis_available
from services.utils.error_types import FILE_IO_ERRORS, REDIS_ERRORS

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_LOCK_PATH = _PROJECT_ROOT / "data" / "db_restore.lock"
_STALE_AFTER_S = float(redis_keys.TTL_DB_RESTORE_IN_PROGRESS)
_CACHE_TTL_S = 0.25
_REDIS_CONNECT_TIMEOUT_S = 1.0


class DatabaseRestoreInProgress(Exception):
    """Raised when a caller opens a DB session during a live restore."""


class DatabaseRestoreBusy(Exception):
    """Raised when a second restore tries to start while one is running."""


class _RestoreGateState:
    """Process-local restore flag, lock depth, and Redis lookup cache."""

    lock = threading.Lock()
    depth = 0
    cache_value = False
    cache_at = 0.0


def restore_lock_path() -> Path:
    """Return the lock-file path shared by API workers and CLI restore."""
    override = os.getenv("MINDGRAPH_DB_RESTORE_LOCK", "").strip()
    if override:
        return Path(override)
    return _DEFAULT_LOCK_PATH


def is_db_restore_in_progress() -> bool:
    """Return True while a restore holds the cluster gate."""
    if _RestoreGateState.depth > 0:
        return True
    if _lock_file_is_fresh():
        return True
    return _cached_redis_flag()


def raise_if_db_restore_in_progress() -> None:
    """Abort a DB session open when restore has wiped the schema."""
    if is_db_restore_in_progress():
        raise DatabaseRestoreInProgress("Database restore is in progress")


def begin_db_restore() -> None:
    """Publish the restore gate. Nested calls in this process share one hold."""
    with _RestoreGateState.lock:
        if _RestoreGateState.depth > 0:
            _RestoreGateState.depth += 1
            return
        if _foreign_restore_holds_gate():
            raise DatabaseRestoreBusy("A database restore is already in progress")
        _write_lock_file()
        _publish_redis_flag()
        _RestoreGateState.depth = 1
        _invalidate_cache()
    logger.info("[DBImport] Restore gate on; API workers will pause database traffic")


def end_db_restore() -> None:
    """Release one hold and clear the gate when the last holder finishes."""
    with _RestoreGateState.lock:
        if _RestoreGateState.depth <= 0:
            return
        _RestoreGateState.depth -= 1
        if _RestoreGateState.depth > 0:
            return
        _clear_lock_file()
        _clear_redis_flag()
        _invalidate_cache()
    logger.info("[DBImport] Restore gate off")


@contextmanager
def db_restore_gate() -> Iterator[None]:
    """Hold the restore gate for the wipe, pg_restore, and Alembic window."""
    begin_db_restore()
    try:
        yield
    finally:
        end_db_restore()


def reset_db_restore_gate_for_tests() -> None:
    """Drop process-local gate state. Tests use this between cases."""
    with _RestoreGateState.lock:
        _RestoreGateState.depth = 0
        _invalidate_cache()
        try:
            restore_lock_path().unlink(missing_ok=True)
        except FILE_IO_ERRORS as exc:
            logger.warning("[DBImport] Could not reset restore lock: %s", exc)


def _invalidate_cache() -> None:
    """Forget the cached Redis lookup."""
    _RestoreGateState.cache_value = False
    _RestoreGateState.cache_at = 0.0


def _foreign_restore_holds_gate() -> bool:
    """True when another process already published a live restore gate."""
    if _lock_file_is_fresh():
        payload = _read_lock_payload()
        owner = payload.get("pid") if payload else None
        return owner != os.getpid()
    return _redis_flag_is_set()


def _lock_file_is_fresh() -> bool:
    """True when the lock file exists, is unexpired, and its owner is alive."""
    payload = _read_lock_payload()
    if payload is None:
        return False
    started_at = payload.get("started_at")
    owner = payload.get("pid")
    if not isinstance(started_at, (int, float)):
        return False
    if time.time() - float(started_at) > _STALE_AFTER_S:
        _clear_lock_file()
        return False
    if isinstance(owner, int) and not _pid_is_alive(owner):
        _clear_lock_file()
        return False
    return True


def _read_lock_payload() -> dict[str, object] | None:
    """Load the lock file JSON, or None when it is missing or unreadable."""
    path = restore_lock_path()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except FILE_IO_ERRORS as exc:
        logger.warning("[DBImport] Could not read restore lock: %s", exc)
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if isinstance(payload, dict):
        return payload
    return None


def _write_lock_file() -> None:
    """Create the restore lock file for sibling processes on this host."""
    path = restore_lock_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"pid": os.getpid(), "started_at": time.time()}
        path.write_text(json.dumps(payload), encoding="utf-8")
    except FILE_IO_ERRORS as exc:
        logger.warning("[DBImport] Could not write restore lock: %s", exc)


def _clear_lock_file() -> None:
    """Remove the restore lock file if this process owns it or it is stale."""
    path = restore_lock_path()
    payload = _read_lock_payload()
    owner = payload.get("pid") if payload else None
    if isinstance(owner, int) and owner != os.getpid() and _pid_is_alive(owner):
        return
    try:
        path.unlink(missing_ok=True)
    except FILE_IO_ERRORS as exc:
        logger.warning("[DBImport] Could not clear restore lock: %s", exc)


def _pid_is_alive(pid: int) -> bool:
    """Return True when ``pid`` still exists on this host."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _cached_redis_flag() -> bool:
    """Return the Redis restore flag, cached briefly for request middleware."""
    now = time.monotonic()
    with _RestoreGateState.lock:
        if now - _RestoreGateState.cache_at < _CACHE_TTL_S:
            return _RestoreGateState.cache_value
    value = _redis_flag_is_set()
    with _RestoreGateState.lock:
        _RestoreGateState.cache_value = value
        _RestoreGateState.cache_at = time.monotonic()
    return value


def _redis_flag_is_set() -> bool:
    """Read the cluster restore flag from Redis when a client is available."""
    client = _redis_client()
    if client is None:
        return False
    try:
        return bool(client.get(redis_keys.DB_RESTORE_IN_PROGRESS))
    except REDIS_ERRORS as exc:
        logger.debug("[DBImport] Restore gate Redis read failed: %s", exc)
        return False
    finally:
        _close_ephemeral_redis(client)


def _publish_redis_flag() -> None:
    """Set the Redis restore flag so other hosts pause too."""
    client = _redis_client()
    if client is None:
        return
    try:
        client.set(
            redis_keys.DB_RESTORE_IN_PROGRESS,
            str(os.getpid()),
            ex=redis_keys.TTL_DB_RESTORE_IN_PROGRESS,
        )
    except REDIS_ERRORS as exc:
        logger.warning("[DBImport] Could not publish restore gate to Redis: %s", exc)
    finally:
        _close_ephemeral_redis(client)


def _clear_redis_flag() -> None:
    """Delete the Redis restore flag after this process finishes restore."""
    client = _redis_client()
    if client is None:
        return
    try:
        client.delete(redis_keys.DB_RESTORE_IN_PROGRESS)
    except REDIS_ERRORS as exc:
        logger.warning("[DBImport] Could not clear restore gate in Redis: %s", exc)
    finally:
        _close_ephemeral_redis(client)


def _redis_client() -> redis.Redis | None:
    """Return the app Redis client, or a short-lived CLI client."""
    if is_redis_available():
        client = get_redis()
        if client is not None:
            return client
    redis_url = os.getenv("REDIS_URL", "").strip()
    if not redis_url:
        return None
    try:
        return redis.from_url(
            redis_url,
            socket_connect_timeout=_REDIS_CONNECT_TIMEOUT_S,
            socket_timeout=_REDIS_CONNECT_TIMEOUT_S,
        )
    except REDIS_ERRORS as exc:
        logger.debug("[DBImport] Restore gate Redis connect failed: %s", exc)
        return None


def _close_ephemeral_redis(client: redis.Redis) -> None:
    """Close a CLI Redis client; leave the app pool client open."""
    if is_redis_available() and client is get_redis():
        return
    try:
        client.close()
    except REDIS_ERRORS as exc:
        logger.debug("[DBImport] Restore gate Redis close failed: %s", exc)
