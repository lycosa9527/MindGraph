"""Redis circuit breaker state transitions."""

import pytest

from services.redis import redis_circuit_breaker
from services.redis.redis_circuit_breaker import RedisCircuitBreaker


class _Clock:
    """Controllable stand-in for ``time.monotonic``."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(name="clock")
def fixture_clock(monkeypatch: pytest.MonkeyPatch) -> _Clock:
    """Patch the breaker's clock."""
    clock = _Clock()
    monkeypatch.setattr(redis_circuit_breaker.time, "monotonic", clock)
    return clock


def _open_breaker() -> RedisCircuitBreaker:
    breaker = RedisCircuitBreaker(failure_threshold=2, cooldown_s=10.0)
    breaker.record_failure()
    breaker.record_failure()
    return breaker


def test_threshold_opens_and_cooldown_allows_one_probe(clock: _Clock) -> None:
    """After the cooldown exactly one probe passes; the rest wait for its verdict."""
    breaker = _open_breaker()
    assert breaker.state == "open"
    assert breaker.allow_request() is False

    clock.now += 10.0
    assert breaker.allow_request() is True
    assert breaker.state == "half_open"
    assert breaker.allow_request() is False


def test_probe_success_closes(clock: _Clock) -> None:
    """A successful probe closes the breaker."""
    breaker = _open_breaker()
    clock.now += 10.0
    assert breaker.allow_request() is True
    breaker.record_success()
    assert breaker.state == "closed"
    assert breaker.allow_request() is True


def test_unanswered_probe_is_replaced_after_cooldown(clock: _Clock) -> None:
    """A probe that never reports cannot leave the breaker stuck half-open."""
    breaker = _open_breaker()
    clock.now += 10.0
    assert breaker.allow_request() is True

    clock.now += 5.0
    assert breaker.allow_request() is False
    clock.now += 5.0
    assert breaker.allow_request() is True
    assert breaker.state == "half_open"


def test_stale_requests_and_superseded_probes_cannot_change_state(clock: _Clock) -> None:
    """Late replies from an earlier outage cannot release or fail a newer probe."""
    breaker = RedisCircuitBreaker(failure_threshold=1, cooldown_s=10.0)
    first = breaker.acquire()
    assert first is not None
    breaker.record_failure(first)
    breaker.record_success(first)
    assert breaker.state == "open"
    clock.now += 10.0
    probe = breaker.acquire()
    assert probe is not None
    clock.now += 10.0
    replacement = breaker.acquire()
    assert replacement is not None
    breaker.record_failure(first)
    breaker.record_success(probe)
    assert breaker.state == "half_open"
    breaker.record_success(replacement)
    breaker.record_failure(probe)
    assert breaker.state == "closed"
    assert breaker.snapshot()["consecutive_failures"] == 0
