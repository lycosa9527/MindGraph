"""Throttle repeated Redis / Postgres connectivity logs."""

from __future__ import annotations

import logging

import pytest
from sqlalchemy.exc import OperationalError

from services.utils import infra_outage_log
from services.utils.infra_outage_log import (
    InfraOutageLog,
    is_transient_connect_error,
    log_database_loop_failure,
    log_repeat_warning,
    log_retryable_infra_warning,
    reset_infra_outage_log,
    summarize_infra_error,
)


class _Clock:
    """Controllable stand-in for ``time.monotonic``."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(name="clock")
def fixture_clock(monkeypatch: pytest.MonkeyPatch) -> _Clock:
    """Patch the throttle clock."""
    clock = _Clock()
    monkeypatch.setattr(infra_outage_log.time, "monotonic", clock)
    return clock


def test_summarize_strips_sqlalchemy_background_url() -> None:
    """Logged summaries stay on one line and drop the SQLAlchemy docs URL."""
    exc = OperationalError(
        "SELECT 1",
        {},
        Exception("connection timeout expired"),
    )
    summary = summarize_infra_error(exc)
    assert "Background on this error" not in summary
    assert "connection timeout expired" in summary


def test_timeout_messages_are_transient() -> None:
    """Connect timeouts from Redis and Postgres are treated as retryable."""
    assert is_transient_connect_error(TimeoutError("Timeout connecting to server"))
    wrapped = OperationalError(
        "SELECT 1",
        {},
        Exception("connection timeout expired"),
    )
    assert is_transient_connect_error(wrapped)
    assert not is_transient_connect_error(ValueError("bad payload"))


def test_first_failure_logs_then_repeats_are_suppressed(clock: _Clock, caplog: pytest.LogCaptureFixture) -> None:
    """A streak logs once, then stays quiet until the reminder interval."""
    throttle = InfraOutageLog(remind_every_s=300.0)
    log = logging.getLogger("tests.infra_outage")
    err = TimeoutError("Timeout connecting to server")

    with caplog.at_level(logging.WARNING, logger=log.name):
        throttle.failure(log, "redis.idle", "[Idle] deferred", err)
        throttle.failure(log, "redis.idle", "[Idle] deferred", err)
        throttle.failure(log, "redis.idle", "[Idle] deferred", err)

    warnings = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "Timeout connecting to server" in warnings[0]

    clock.now += 300.0
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger=log.name):
        throttle.failure(log, "redis.idle", "[Idle] deferred", err)
    reminder = caplog.records[0].getMessage()
    assert "2 similar failures suppressed" in reminder


def test_recovery_logs_once_after_failures(caplog: pytest.LogCaptureFixture) -> None:
    """Recovery emits one info line with the failure count."""
    throttle = InfraOutageLog()
    log = logging.getLogger("tests.infra_outage_recover")
    err = TimeoutError("Timeout connecting to server")
    throttle.failure(log, "db.loop", "[DB] deferred", err)
    throttle.failure(log, "db.loop", "[DB] deferred", err)

    with caplog.at_level(logging.INFO, logger=log.name):
        throttle.recovered(log, "db.loop", "[DB] recovered")
        throttle.recovered(log, "db.loop", "[DB] recovered")

    infos = [record.getMessage() for record in caplog.records if record.levelno == logging.INFO]
    assert infos == ["[DB] recovered after 2 failure(s)"]


def test_transient_database_loop_failure_has_no_traceback(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Connect timeouts warn once and do not dump a traceback."""
    reset_infra_outage_log()
    log = logging.getLogger("tests.infra_outage_db_transient")
    err = OperationalError("SELECT 1", {}, Exception("connection timeout expired"))
    with caplog.at_level(logging.WARNING, logger=log.name):
        log_database_loop_failure(
            log,
            "markets.reconciliation",
            "[Markets] Reconciliation deferred; database unreachable",
            "[Markets] Reconciliation batch failed",
            err,
        )
        log_database_loop_failure(
            log,
            "markets.reconciliation",
            "[Markets] Reconciliation deferred; database unreachable",
            "[Markets] Reconciliation batch failed",
            err,
        )
    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert warnings[0].exc_info is None
    assert "database unreachable" in warnings[0].getMessage()


def test_retryable_warning_keeps_unexpected_format(caplog: pytest.LogCaptureFixture) -> None:
    """Non-connect failures still use the caller's original warning text."""
    reset_infra_outage_log()
    log = logging.getLogger("tests.infra_outage_warn")
    err = ValueError("bad payload")
    with caplog.at_level(logging.WARNING, logger=log.name):
        log_retryable_infra_warning(
            log,
            "mindmate.session_meta",
            "[MindmateSeminar] session meta read deferred; Redis unreachable",
            "[MindmateSeminar] session meta read failed code=%s: %s",
            err,
            "ABC-123",
            err,
        )
    assert caplog.records[0].getMessage() == ("[MindmateSeminar] session meta read failed code=ABC-123: bad payload")


def test_unexpected_database_error_keeps_traceback(caplog: pytest.LogCaptureFixture) -> None:
    """Non-connect database errors still log a traceback."""
    log = logging.getLogger("tests.infra_outage_db")
    with caplog.at_level(logging.ERROR, logger=log.name):
        try:
            raise ValueError("constraint failed")
        except ValueError as exc:
            log_database_loop_failure(
                log,
                "markets.reconciliation",
                "[Markets] deferred",
                "[Markets] Reconciliation batch failed",
                exc,
            )
    assert any(record.exc_info for record in caplog.records)


def test_repeat_warning_logs_once_then_suppresses(caplog: pytest.LogCaptureFixture) -> None:
    """A hot rate-limit key warns once until the reminder interval."""
    reset_infra_outage_log()
    log = logging.getLogger("tests.infra_outage_repeat")
    with caplog.at_level(logging.WARNING, logger=log.name):
        log_repeat_warning(log, "rate_limit.api_demo:user:1", "[RateLimiter] Limit exceeded: %s", "demo")
        log_repeat_warning(log, "rate_limit.api_demo:user:1", "[RateLimiter] Limit exceeded: %s", "demo")
    warnings = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert warnings == ["[RateLimiter] Limit exceeded: demo"]
