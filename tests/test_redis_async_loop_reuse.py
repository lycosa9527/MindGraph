"""Async Redis client must not outlive the asyncio loop that created it."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from services.redis import redis_async_client


def test_get_async_redis_rebuilds_after_loop_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Celery prefork runs ``asyncio.run`` per task; the second loop needs a new client."""
    built: list[MagicMock] = []

    def _fake_build() -> MagicMock:
        client = MagicMock(name=f"redis-{len(built)}")
        client.aclose = AsyncMock()
        built.append(client)
        return client

    monkeypatch.setattr(redis_async_client, "_build_async_client", _fake_build)

    async def _use() -> object:
        return redis_async_client.get_async_redis()

    async def _reset() -> None:
        await redis_async_client.close_async_redis()

    asyncio.run(_reset())
    first = asyncio.run(_use())
    second = asyncio.run(_use())
    assert first is not second
    assert len(built) == 2
    for client in built:
        client.aclose.assert_awaited_once_with()
    asyncio.run(_reset())


def test_interleaved_loops_keep_their_own_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    """Another loop cannot evict or shut down an in-use pool."""
    first = MagicMock(aclose=AsyncMock())
    second = MagicMock(aclose=AsyncMock())
    build = MagicMock(side_effect=[first, second])
    monkeypatch.setattr(redis_async_client, "_build_async_client", build)

    async def use() -> object:
        return redis_async_client.get_async_redis()

    with asyncio.Runner() as outer, asyncio.Runner() as inner:
        assert outer.run(use()) is first
        assert inner.run(use()) is second
        assert outer.run(use()) is first
        inner.run(redis_async_client.close_async_redis())
        second.aclose.assert_awaited_once_with()
        first.aclose.assert_not_awaited()
        assert outer.run(use()) is first
    first.aclose.assert_awaited_once_with()
    second.aclose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_close_does_not_erase_a_replacement_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    """Acquiring while aclose yields must not resurrect or discard the old pool."""
    started = asyncio.Event()
    finish = asyncio.Event()

    async def slow_close() -> None:
        started.set()
        await finish.wait()

    original = MagicMock(aclose=AsyncMock(side_effect=slow_close))
    replacement = MagicMock(aclose=AsyncMock())
    monkeypatch.setattr(redis_async_client, "_build_async_client", MagicMock(side_effect=[original, replacement]))
    assert redis_async_client.get_async_redis() is original
    closing = asyncio.create_task(redis_async_client.close_async_redis())
    await asyncio.wait_for(started.wait(), timeout=1)
    try:
        assert redis_async_client.get_async_redis() is replacement
    finally:
        finish.set()
        await closing
    assert redis_async_client.get_async_redis() is replacement
    await redis_async_client.close_async_redis()
    replacement.aclose.assert_awaited_once_with()
