"""Offline command replay, fallback, and transaction regression tests."""

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest
from redis.exceptions import AuthenticationError, MaxConnectionsError, ResponseError
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from services.redis import redis_async_client, redis_async_ops, redis_retry
from services.redis.redis_async_ops import AsyncRedisOps
from services.redis.redis_circuit_breaker import RedisCircuitBreaker
from services.redis.redis_client import GETDEL_FALLBACK, RedisOps, _RedisCapabilities, _RedisState


@pytest.fixture(name="breaker")
def fixture_breaker(monkeypatch: pytest.MonkeyPatch) -> RedisCircuitBreaker:
    """Use one isolated breaker for both sync and async operations."""
    breaker = RedisCircuitBreaker()
    monkeypatch.setattr(redis_retry, "get_breaker", lambda: breaker)
    monkeypatch.setattr(redis_retry, "is_breaker_enabled", lambda: True)
    monkeypatch.setattr(redis_retry, "RETRY_BASE_DELAY", 0)
    monkeypatch.setattr(redis_async_ops, "_get_breaker", lambda: breaker)
    monkeypatch.setattr(redis_async_ops, "_breaker_enabled", lambda: True)
    monkeypatch.setattr(redis_async_ops, "_RETRY_BASE_DELAY", 0)
    return breaker


@pytest.fixture(name="clients")
def fixture_clients(monkeypatch: pytest.MonkeyPatch, breaker: RedisCircuitBreaker) -> tuple[MagicMock, AsyncMock]:
    """Client methods are local mocks; async pipelines themselves are synchronous factories."""
    assert breaker.state == "closed"
    sync = MagicMock()
    asynchronous = AsyncMock()
    asynchronous.pipeline = MagicMock()
    monkeypatch.setattr(_RedisState, "_client", sync)
    monkeypatch.setattr(redis_async_ops, "get_async_redis", lambda: asynchronous)
    return sync, asynchronous


@pytest.mark.asyncio
async def test_pool_retries_never_repeat_lost_replies(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Exercise real redis-py retry objects with offline failing callables."""
    monkeypatch.setenv("REDIS_URL", "redis://example-user:placeholder@example.invalid:6379/1?password=option")
    monkeypatch.setenv("REDIS_SOCKET_TIMEOUT", "0.5")
    monkeypatch.setenv("REDIS_SOCKET_CONNECT_TIMEOUT", "0.25")
    monkeypatch.setenv("REDIS_ASYNC_POOL_TIMEOUT", "1")
    sync_send = MagicMock(side_effect=RedisConnectionError("reply lost"))
    with pytest.raises(RedisConnectionError):
        redis_retry.build_client_retry().call_with_retry(sync_send, MagicMock())
    sync_send.assert_called_once_with()
    with caplog.at_level(logging.INFO):
        client = redis_async_client.get_async_redis()
    try:
        assert "example.invalid:6379" in caplog.text
        assert "placeholder" not in caplog.text
        assert "password=option" not in caplog.text
        options = client.connection_pool.connection_kwargs
        assert options["socket_timeout"] == 0.5
        async_send = AsyncMock(side_effect=RedisConnectionError("reply lost"))
        with pytest.raises(RedisConnectionError):
            await options["retry"].call_with_retry(async_send, AsyncMock())
        async_send.assert_awaited_once_with()
    finally:
        await redis_async_client.close_async_redis()


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [RedisConnectionError("lost"), RedisTimeoutError("slow")])
async def test_safe_reads_retry_but_writes_do_not(clients, breaker, error) -> None:
    """GET reconnects, but DEL could otherwise delete a newer key after a lost reply."""
    sync, asynchronous = clients
    sync.get.side_effect = [error, "ok"]
    asynchronous.get.side_effect = [error, b"ok"]
    assert RedisOps.get("k") == "ok"
    assert await AsyncRedisOps.get("k") == "ok"
    assert sync.get.call_count == asynchronous.get.await_count == 2
    sync.delete.side_effect = error
    asynchronous.delete.side_effect = error
    assert not RedisOps.delete("k")
    assert not await AsyncRedisOps.delete("k")
    assert sync.delete.call_count == asynchronous.delete.await_count == 1
    sync.getdel.side_effect = error
    asynchronous.getdel.side_effect = error
    assert RedisOps.get_and_delete("k") is None
    assert await AsyncRedisOps.get_and_delete("k") is None
    assert sync.getdel.call_count == asynchronous.getdel.await_count == 1
    assert breaker.snapshot()["consecutive_failures"] == 4


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [AuthenticationError(), MaxConnectionsError(), RedisConnectionError("No connection available.")],
)
async def test_no_retry_for_refused_or_saturated_pool(clients, error) -> None:
    """Do not pay a second pool acquisition timeout or retry rejected authentication."""
    sync, asynchronous = clients
    sync.get.side_effect = asynchronous.get.side_effect = error
    assert RedisOps.get("k") is None
    assert await AsyncRedisOps.get("k") is None
    assert sync.get.call_count == asynchronous.get.await_count == 1


@pytest.mark.asyncio
async def test_fallback_only_for_missing_command(clients, monkeypatch: pytest.MonkeyPatch) -> None:
    """Other response errors must not trigger further writes or disable process capabilities."""
    sync, asynchronous = clients
    monkeypatch.setattr(_RedisCapabilities, "delex", True)
    sync.getdel.side_effect = asynchronous.getdel.side_effect = ResponseError("GETDEL rejected")
    sync.delex.side_effect = asynchronous.delex.side_effect = ResponseError("WRONGTYPE")
    assert RedisOps.get_and_delete("k") is None
    assert await AsyncRedisOps.get_and_delete("k") is None
    assert not RedisOps.compare_and_delete("k", "old")
    assert not await AsyncRedisOps.compare_and_delete("k", "old")
    assert _RedisCapabilities.delex
    sync.eval.assert_not_called()
    asynchronous.eval.assert_not_awaited()
    sync.getdel.side_effect = asynchronous.getdel.side_effect = ResponseError("unknown command 'GETDEL'")
    sync.eval.return_value = "v"
    asynchronous.eval.return_value = b"v"
    assert RedisOps.get_and_delete("k") == "v"
    assert await AsyncRedisOps.get_and_delete("k") == "v"
    sync.eval.assert_called_once_with(GETDEL_FALLBACK, 1, "k")
    asynchronous.eval.assert_awaited_once_with(GETDEL_FALLBACK, 1, "k")


@pytest.mark.asyncio
async def test_atomic_list_pop_and_counter_ttl(clients) -> None:
    """A second consumer cannot interleave a pop; disconnection cannot split counter and TTL."""
    sync, asynchronous = clients
    for count in (0, -1):
        assert RedisOps.list_pop_many("k", count) == []
        assert await AsyncRedisOps.list_pop_many("k", count) == []
    sync.pipeline.assert_not_called()
    asynchronous.pipeline.assert_not_called()
    pipe = asynchronous.pipeline.return_value
    pipe.__aenter__.return_value = pipe
    pipe.execute = AsyncMock(side_effect=[[[b"v"], True], [1, True], [1.25, True], [1, True]])
    assert await AsyncRedisOps.list_pop_many("k", 2) == ["v"]
    pipe.lrange.assert_called_once_with("k", 0, 1)
    pipe.ltrim.assert_called_once_with("k", 2, -1)
    assert await AsyncRedisOps.increment("counter", 30) == 1
    assert await AsyncRedisOps.increment_float("total", 1.25, 30) == 1.25
    assert await AsyncRedisOps.set_add("set", "v", 30)
    assert asynchronous.pipeline.call_count == 4
    assert all(call.kwargs["transaction"] for call in asynchronous.pipeline.call_args_list)
    assert pipe.execute.await_count == 4
    sync.expire.return_value = asynchronous.expire.return_value = False
    assert not RedisOps.set_ttl("absent", 60)
    assert not await AsyncRedisOps.set_ttl("absent", 60)


@pytest.mark.asyncio
async def test_open_breaker_does_not_share_mutable_defaults(clients, breaker) -> None:
    """Callers can safely mutate empty fallback values across unrelated requests."""
    sync, asynchronous = clients
    for _ in range(breaker.failure_threshold):
        breaker.record_failure()
    RedisOps.hash_get_all("a")["field"] = "v"
    (await AsyncRedisOps.list_range("b", 0, -1)).append("v")
    assert RedisOps.hash_get_all("other") == {}
    assert await AsyncRedisOps.list_range("other", 0, -1) == []
    sync.hgetall.assert_not_called()
    asynchronous.lrange.assert_not_awaited()
