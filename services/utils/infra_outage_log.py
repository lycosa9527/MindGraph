"""Throttle repeated Redis / Postgres connectivity logs.

Background loops retry every few seconds. A single stalled worker can
otherwise emit a traceback or warning on every tick. Callers keep retrying;
this helper logs the first failure, a periodic reminder, and one recovery.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Optional

_REMIND_EVERY_S = 300.0
_MAX_SUMMARY_LEN = 200
_TRANSIENT_MARKERS = (
    "connection timeout expired",
    "timeout connecting to server",
    "timeout connecting",
    "connection refused",
    "could not connect",
    "connect call failed",
    "server closed the connection",
    "connection reset by peer",
    "name or service not known",
    "temporary failure in name resolution",
    "too many connections",
    "remaining connection slots",
    "the database system is starting",
    "the database system is shutting down",
    "the database system is in recovery",
)


class _OutageEntry:
    """Per-key failure streak."""

    def __init__(self, now: float) -> None:
        """Start a streak at the first failure."""
        self.started_at = now
        self.last_logged_at = now
        self.failures = 1
        self.suppressed = 0


class InfraOutageLog:
    """Process-local throttle for repeated infrastructure connect failures."""

    def __init__(self, remind_every_s: float = _REMIND_EVERY_S) -> None:
        """Create an empty throttle with the given reminder interval."""
        self.remind_every_s = max(1.0, remind_every_s)
        self._entries: dict[str, _OutageEntry] = {}
        self._lock = threading.Lock()

    def failure(
        self,
        logger: logging.Logger,
        key: str,
        message: str,
        exc: BaseException,
        *,
        level: int = logging.WARNING,
    ) -> None:
        """Log the first failure, then reminders with a suppressed count."""
        now = time.monotonic()
        summary = summarize_infra_error(exc)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self._entries[key] = _OutageEntry(now)
                suppressed = 0
                should_log = True
            else:
                entry.failures += 1
                if now - entry.last_logged_at >= self.remind_every_s:
                    should_log = True
                    suppressed = entry.suppressed
                    entry.suppressed = 0
                    entry.last_logged_at = now
                else:
                    should_log = False
                    suppressed = 0
                    entry.suppressed += 1
        if not should_log:
            return
        if suppressed:
            logger.log(
                level,
                "%s (%s); %d similar failures suppressed",
                message,
                summary,
                suppressed,
            )
            return
        logger.log(level, "%s: %s", message, summary)

    def repeat(
        self,
        logger: logging.Logger,
        key: str,
        message: str,
        *args: object,
        level: int = logging.WARNING,
    ) -> None:
        """Log the first repeated warning, then reminders with a suppressed count."""
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self._entries[key] = _OutageEntry(now)
                suppressed = 0
                should_log = True
            else:
                entry.failures += 1
                if now - entry.last_logged_at >= self.remind_every_s:
                    should_log = True
                    suppressed = entry.suppressed
                    entry.suppressed = 0
                    entry.last_logged_at = now
                else:
                    should_log = False
                    suppressed = 0
                    entry.suppressed += 1
        if not should_log:
            return
        text = message % args if args else message
        if suppressed:
            logger.log(level, "%s; %d similar warnings suppressed", text, suppressed)
            return
        logger.log(level, "%s", text)

    def recovered(self, logger: logging.Logger, key: str, message: str) -> None:
        """Log once when a previously failing key succeeds again."""
        with self._lock:
            entry = self._entries.pop(key, None)
        if entry is None:
            return
        logger.info("%s after %d failure(s)", message, entry.failures)


class _OutageLogState:
    """Process-wide throttle holder."""

    instance: Optional[InfraOutageLog] = None
    lock = threading.Lock()


def get_infra_outage_log() -> InfraOutageLog:
    """Return the per-process outage log throttle."""
    if _OutageLogState.instance is not None:
        return _OutageLogState.instance
    with _OutageLogState.lock:
        if _OutageLogState.instance is None:
            _OutageLogState.instance = InfraOutageLog()
    return _OutageLogState.instance


def reset_infra_outage_log() -> None:
    """Drop throttle state. Tests use this between cases."""
    with _OutageLogState.lock:
        _OutageLogState.instance = InfraOutageLog()


def summarize_infra_error(exc: BaseException) -> str:
    """Return a one-line error summary without SQLAlchemy background URLs."""
    text = str(exc).strip() or type(exc).__name__
    first = text.splitlines()[0].strip()
    marker = "(Background on this error"
    if marker in first:
        first = first.split(marker, 1)[0].strip()
    if len(first) > _MAX_SUMMARY_LEN:
        first = first[: _MAX_SUMMARY_LEN - 3] + "..."
    return f"{type(exc).__name__}: {first}"


def _exception_chain(exc: BaseException) -> list[BaseException]:
    """Walk ``__cause__`` then ``__context__`` without cycling."""
    chain: list[BaseException] = []
    seen: set[int] = set()
    current: Optional[BaseException] = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        current = current.__cause__ or current.__context__
    return chain


def is_transient_connect_error(exc: BaseException) -> bool:
    """Return True when ``exc`` is a retryable Redis or Postgres connect failure."""
    for item in _exception_chain(exc):
        if isinstance(item, (TimeoutError, ConnectionError)):
            return True
        text = str(item).lower()
        if any(marker in text for marker in _TRANSIENT_MARKERS):
            return True
        type_name = type(item).__name__.lower()
        if type_name in {"connectionerror", "timeouterror", "busyloadingerror"}:
            return True
        if type_name in {"operationalerror", "interfaceerror"}:
            if any(marker in text for marker in _TRANSIENT_MARKERS) or "timeout" in text:
                return True
    return False


def log_transient_failure(
    logger: logging.Logger,
    key: str,
    message: str,
    exc: BaseException,
    *,
    level: int = logging.WARNING,
) -> None:
    """Throttle a transient connectivity failure on the process outage log."""
    get_infra_outage_log().failure(logger, key, message, exc, level=level)


def log_transient_recovery(logger: logging.Logger, key: str, message: str) -> None:
    """Emit one recovery line if ``key`` had been failing."""
    get_infra_outage_log().recovered(logger, key, message)


def log_database_loop_failure(
    logger: logging.Logger,
    key: str,
    transient_message: str,
    unexpected_message: str,
    exc: BaseException,
) -> None:
    """Warn once for a connect outage; keep a traceback for unexpected DB errors."""
    if is_transient_connect_error(exc):
        log_transient_failure(logger, key, transient_message, exc)
        return
    logger.exception(unexpected_message)


def log_repeat_warning(
    logger: logging.Logger,
    key: str,
    message: str,
    *args: object,
    level: int = logging.WARNING,
) -> None:
    """Throttle a repeated warning that is not an infrastructure exception."""
    get_infra_outage_log().repeat(logger, key, message, *args, level=level)


def log_retryable_infra_warning(
    logger: logging.Logger,
    key: str,
    transient_message: str,
    unexpected_message: str,
    exc: BaseException,
    *unexpected_args: object,
    unexpected_level: int = logging.WARNING,
) -> None:
    """Throttle connect outages; otherwise emit the caller's existing log line."""
    if is_transient_connect_error(exc):
        log_transient_failure(logger, key, transient_message, exc)
        return
    logger.log(unexpected_level, unexpected_message, *unexpected_args)
