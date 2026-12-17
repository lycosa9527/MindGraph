"""Pool budget stays inside the production Postgres ceiling."""

from __future__ import annotations

import pytest

from config.db_pool_budget import (
    ADMIN_RESERVE_CONNECTIONS,
    DEFAULT_ASYNC_MAX_OVERFLOW,
    DEFAULT_ASYNC_POOL_SIZE,
    DEFAULT_SYNC_MAX_OVERFLOW,
    DEFAULT_SYNC_POOL_SIZE,
    MANAGED_MAX_CONNECTIONS,
    SUPERUSER_RESERVED_CONNECTIONS,
    celery_process_slots,
    connection_demand,
    uvicorn_worker_slots,
    validate_pool_limits,
)


@pytest.mark.parametrize(
    "limits",
    [(0, 1, 1, 1, 60), (1, -1, 1, 1, 60), (6, 2, 0, 1, 60), (6, 2, 1, -1, 60), (6, 2, 1, 1, 0)],
)
def test_reject_unbounded_pool_settings(limits: tuple[int, int, int, int, int]) -> None:
    """SQLAlchemy treats size zero and overflow -1 as unlimited."""
    with pytest.raises(ValueError, match="DATABASE_"):
        validate_pool_limits(*limits)


def test_zero_overflow_is_bounded() -> None:
    """Disabling overflow is a valid way to stay within a connection cap."""
    validate_pool_limits(2, 0, 1, 0, 30)


def test_default_topology_fits_default_postgres() -> None:
    """Four API workers and four Celery children fit a 100-connection server."""
    demand = connection_demand(
        uvicorn_workers=4,
        celery_processes=4,
        async_pool_size=DEFAULT_ASYNC_POOL_SIZE,
        async_max_overflow=DEFAULT_ASYNC_MAX_OVERFLOW,
        sync_pool_size=DEFAULT_SYNC_POOL_SIZE,
        sync_max_overflow=DEFAULT_SYNC_MAX_OVERFLOW,
    )
    assert demand <= 100
    assert demand <= MANAGED_MAX_CONNECTIONS


def test_production_pool_that_exhausted_postgres_does_not_fit() -> None:
    """The pool in the production outage (50 + 100 overflow) exceeds 175 slots."""
    demand = connection_demand(
        uvicorn_workers=1,
        celery_processes=0,
        async_pool_size=50,
        async_max_overflow=100,
        sync_pool_size=5,
        sync_max_overflow=10,
    )
    usable = MANAGED_MAX_CONNECTIONS - SUPERUSER_RESERVED_CONNECTIONS
    assert demand > usable


def test_worker_slots_follow_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Launcher env wins over the CPU cap."""
    monkeypatch.setenv("UVICORN_WORKERS", "2")
    monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
    assert uvicorn_worker_slots() == 2
    monkeypatch.setenv("CELERY_WORKER_CONCURRENCY", "3")
    assert celery_process_slots() == 3


def test_reserves_are_part_of_demand() -> None:
    """Admin sessions and the superuser reserve are not given to the app pool."""
    demand = connection_demand(
        uvicorn_workers=0,
        celery_processes=0,
        async_pool_size=0,
        async_max_overflow=0,
        sync_pool_size=0,
        sync_max_overflow=0,
    )
    assert demand == ADMIN_RESERVE_CONNECTIONS + SUPERUSER_RESERVED_CONNECTIONS
