"""Offline Redis startup, replacement and configuration tests."""

import logging
from unittest.mock import MagicMock

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from services.redis import redis_client, redis_retry
from services.redis.redis_client import (
    RedisStartupError,
    _apply_redis_startup_config,
    _RedisCapabilities,
    _RedisState,
    close_redis_sync,
    get_redis,
    init_redis_sync,
    is_redis_available,
    redis_delex_enabled,
)


@pytest.fixture(autouse=True)
def isolate_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never use a preexisting client or inherited Redis endpoint."""
    monkeypatch.setattr(_RedisState, "_client", None)
    monkeypatch.setattr(_RedisCapabilities, "delex", False)
    monkeypatch.setattr(_RedisCapabilities, "idmpauto", False)
    monkeypatch.setattr(redis_retry, "RETRY_BASE_DELAY", 0)
    monkeypatch.setenv("REDIS_URL", "redis://example.invalid:6390")
    monkeypatch.setenv("REDIS_SOCKET_TIMEOUT", "0.75")
    monkeypatch.setenv("REDIS_SOCKET_CONNECT_TIMEOUT", "0.25")
    monkeypatch.setenv("REDIS_MAX_CONNECTIONS", "8")


def test_runtime_tuning_does_not_config_set_io_threads():
    """io-threads is immutable; startup must leave it out of CONFIG SET."""
    client = MagicMock()
    client.config_get.return_value = {"appendonly": "yes", "appendfsync": "everysec"}

    _apply_redis_startup_config(client, "7.2.0")

    keys = [call.args[0] for call in client.config_set.call_args_list]
    assert "io-threads" not in keys
    assert "io-threads-do-reads" not in keys
    assert "lazyfree-lazy-eviction" in keys


def test_failed_ping_closes_candidate_and_redacts_url(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Startup exceptions and log records must never echo connection URLs."""
    url = "redis://example-user:placeholder@example.invalid:6390/1?password=hidden-option"
    monkeypatch.setenv("REDIS_URL", url)
    client = MagicMock()
    client.ping.side_effect = RedisConnectionError(url)
    monkeypatch.setattr(redis_client.redis, "from_url", MagicMock(return_value=client))
    with caplog.at_level(logging.INFO), pytest.raises(RedisStartupError) as error:
        init_redis_sync()
    assert "example.invalid:6390" in caplog.text
    for token in ("example-user", "placeholder", "hidden-option"):
        assert token not in caplog.text
        assert token not in str(error.value)
    assert not is_redis_available()
    assert client.ping.call_count == 3
    client.close.assert_called_once_with()


def test_transient_startup_probe_retries_without_replaying_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only PING and INFO are retried before the new pool becomes visible."""
    client = MagicMock()
    client.info.side_effect = [RedisConnectionError("lost"), {"redis_version": "7.2.0"}]
    monkeypatch.setattr(redis_client.redis, "from_url", MagicMock(return_value=client))
    assert init_redis_sync()
    assert client.ping.call_count == client.info.call_count == 2
    settings = [call.args[0] for call in client.config_set.call_args_list]
    assert settings.count("lazyfree-lazy-eviction") == 1
    close_redis_sync()


def test_validation_failure_preserves_previous_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    """A rejected replacement cannot overwrite the last validated client or flags."""
    current = MagicMock()
    invalid = MagicMock()
    replacement = MagicMock()
    current.info.return_value = {"redis_version": "7.2.0"}
    invalid.info.return_value = {"redis_version": "8.6.0"}
    replacement.info.return_value = {"redis_version": "8.4.0"}
    build = MagicMock(side_effect=[current, invalid, replacement])
    monkeypatch.setattr(redis_client.redis, "from_url", build)
    monkeypatch.setattr(redis_client, "_redis_py_supports_xadd_idmpauto", lambda: False)
    assert init_redis_sync()
    assert build.call_args.kwargs["socket_timeout"] == 0.75
    assert build.call_args.kwargs["socket_connect_timeout"] == 0.25
    assert build.call_args.kwargs["retry"].get_retries() == 0
    with pytest.raises(RedisStartupError):
        init_redis_sync()
    assert get_redis() is current
    assert not redis_delex_enabled()
    invalid.close.assert_called_once_with()
    current.close.assert_not_called()
    assert init_redis_sync()
    current.close.assert_called_once_with()
    assert get_redis() is replacement
    assert redis_delex_enabled()
    close_redis_sync()
    close_redis_sync()
    replacement.close.assert_called_once_with()
    assert get_redis() is None
    assert not redis_delex_enabled()


@pytest.mark.parametrize("timeout", ["bad", "nan", "inf", "-1"])
def test_invalid_timeout_is_controlled_failure(monkeypatch: pytest.MonkeyPatch, timeout: str) -> None:
    """Invalid pool settings do not bypass the startup failure handler."""
    monkeypatch.setenv("REDIS_SOCKET_TIMEOUT", timeout)
    build = MagicMock()
    monkeypatch.setattr(redis_client.redis, "from_url", build)
    with pytest.raises(RedisStartupError):
        init_redis_sync()
    build.assert_not_called()
