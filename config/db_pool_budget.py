"""Worst-case PostgreSQL connection budget for the process topology.

Production starts up to four uvicorn workers and four Celery children. Each
process imports both SQLAlchemy engines and can check out a full pool.
The database this app actually connects to may still be at PostgreSQL's
default of 100 connections, with three reserved for superuser. The pool
defaults fit that ceiling. A managed cluster at 175 still has room.
"""

from __future__ import annotations

import os
import sys

MANAGED_MAX_CONNECTIONS = 175
SUPERUSER_RESERVED_CONNECTIONS = 3
ADMIN_RESERVE_CONNECTIONS = 10
_MAX_CELERY_PROCESSES = 32

# 4 API workers + 4 Celery children on a 100-connection server:
# 8 * (8 async + 2 sync) + 10 admin + 3 superuser = 93.
DEFAULT_ASYNC_POOL_SIZE = 6
DEFAULT_ASYNC_MAX_OVERFLOW = 2
DEFAULT_SYNC_POOL_SIZE = 1
DEFAULT_SYNC_MAX_OVERFLOW = 1


def validate_pool_limits(
    async_pool_size: int,
    async_max_overflow: int,
    sync_pool_size: int,
    sync_max_overflow: int,
    pool_timeout: int,
) -> None:
    """Reject unbounded QueuePool settings before constructing either engine."""
    if min(async_pool_size, sync_pool_size) <= 0:
        raise ValueError("DATABASE_ASYNC_POOL_SIZE and DATABASE_SYNC_POOL_SIZE must be positive")
    if min(async_max_overflow, sync_max_overflow) < 0:
        raise ValueError("DATABASE_ASYNC_MAX_OVERFLOW and DATABASE_SYNC_MAX_OVERFLOW must be nonnegative")
    if pool_timeout <= 0:
        raise ValueError("DATABASE_POOL_TIMEOUT must be positive")


def uvicorn_worker_slots() -> int:
    """Worker count the launcher will start when this env is applied."""
    raw = (os.getenv("UVICORN_WORKERS") or os.getenv("WEB_CONCURRENCY") or "").strip()
    if raw:
        try:
            value = int(raw)
        except ValueError:
            value = 0
        if value > 0:
            return value
    if sys.platform == "win32":
        return 1
    return min(os.cpu_count() or 1, 4)


def celery_process_slots() -> int:
    """Prefork children that each import the database engines."""
    raw = (os.getenv("CELERY_WORKER_CONCURRENCY") or "").strip()
    if not raw:
        return 4
    try:
        value = int(raw)
    except ValueError:
        return 4
    if value < 1:
        return 4
    return min(value, _MAX_CELERY_PROCESSES)


def per_process_connections(
    *,
    async_pool_size: int,
    async_max_overflow: int,
    sync_pool_size: int,
    sync_max_overflow: int,
) -> int:
    """Connections one process can check out from both engines."""
    return async_pool_size + async_max_overflow + sync_pool_size + sync_max_overflow


def connection_demand(
    *,
    uvicorn_workers: int,
    celery_processes: int,
    async_pool_size: int,
    async_max_overflow: int,
    sync_pool_size: int,
    sync_max_overflow: int,
) -> int:
    """Connections required when every process checks out its full pool."""
    per_process = per_process_connections(
        async_pool_size=async_pool_size,
        async_max_overflow=async_max_overflow,
        sync_pool_size=sync_pool_size,
        sync_max_overflow=sync_max_overflow,
    )
    processes = uvicorn_workers + celery_processes
    return processes * per_process + ADMIN_RESERVE_CONNECTIONS + SUPERUSER_RESERVED_CONNECTIONS
