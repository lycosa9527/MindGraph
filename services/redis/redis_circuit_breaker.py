"""
Per-process Redis circuit breaker (G8 from db-tuning audit).
============================================================

Why
---
The Redis wrappers retry transient failures on safe reads with bounded
exponential backoff. That works for
blip-style outages but turns into a self-DoS when Redis is genuinely down:
every request pays the full retry budget before degrading, multiplying tail
latency by the worker count.

A circuit breaker fixes this with a tiny state machine:

* **CLOSED**   — normal operation, every call goes through.
* **OPEN**     — failure threshold tripped; calls short-circuit immediately
  with the caller-supplied default for ``cooldown_s`` seconds.
* **HALF_OPEN**— after the cooldown one probe call is allowed; success
  closes the breaker, failure re-opens it for another cooldown.

This matches the `Release It!` (Nygard) pattern and is the same shape used
inside high-traffic Python services (envoy, hystrix, pybreaker).  We keep
the implementation deliberately tiny so it can be reasoned about in one
screen.

Design choices
--------------
* Per-process state — every uvicorn worker tracks its own breaker so a
  single misbehaving worker does not stop the others from probing.  This
  is a Redis caching breaker, not a distributed one.
* Counts only *connection-class* failures (``ConnectionError`` /
  ``TimeoutError``).  Programming errors (``ResponseError``,
  ``DataError``) must still surface so they can be fixed.
* Disable-by-env (``REDIS_CIRCUIT_BREAKER=false``) so operators can flip
  it off during incidents without redeploying.
* Thread-safe via ``threading.Lock`` for the sync path; the async path
  reuses the same state because asyncio runs single-threaded inside each
  worker.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import os
import threading
import time
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class _State(str, Enum):
    """Three-state circuit breaker FSM."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


def _env_bool(name: str, default: bool) -> bool:
    """Parse a boolean env var with a sane default."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"false", "0", "no", "off", ""}


def _env_int(name: str, default: int) -> int:
    """Parse an integer env var, falling back on the default if unparseable."""
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except (ValueError, TypeError):
        return default


def _env_float(name: str, default: float) -> float:
    """Parse a float env var, falling back on the default if unparseable."""
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except (ValueError, TypeError):
        return default


class RedisCircuitBreaker:
    """Single-instance, thread-safe Redis circuit breaker.

    Attributes
    ----------
    failure_threshold:
        Consecutive connection-class failures that flip CLOSED → OPEN.
    cooldown_s:
        Seconds to remain OPEN before allowing a single probe (HALF_OPEN).
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        cooldown_s: float = 10.0,
    ) -> None:
        """Start closed, with no failed requests."""
        self.failure_threshold = max(1, failure_threshold)
        self.cooldown_s = max(0.1, cooldown_s)
        self._state: _State = _State.CLOSED
        self._consecutive_failures: int = 0
        self._opened_at: float = 0.0
        self._probe_started_at: float = 0.0
        self._generation = 0
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API used by the retry decorators
    # ------------------------------------------------------------------
    @property
    def state(self) -> str:
        """Current breaker state — exposed for the health endpoint."""
        return self._state.value

    def allow_request(self) -> bool:
        """Return whether to attempt a call (legacy boolean interface)."""
        return self.acquire() is not None

    def acquire(self) -> int | None:
        """Return the generation for reporting this result, or None to skip.

        Only one HALF_OPEN probe is admitted per cooldown. Replacing a
        cancelled or slow probe invalidates its eventual result.
        """
        with self._lock:
            if self._state is _State.CLOSED:
                return self._generation

            now = time.monotonic()
            start = self._opened_at if self._state is _State.OPEN else self._probe_started_at
            if now - start < self.cooldown_s:
                return None
            self._generation += 1
            self._state = _State.HALF_OPEN
            self._probe_started_at = now
            logger.info("[RedisBreaker] cooldown elapsed → HALF_OPEN (probe)")
            return self._generation

    def record_success(self, generation: int | None = None) -> None:
        """Reset the failure counter and close the breaker if it was probing."""
        with self._lock:
            if generation is not None and generation != self._generation:
                return
            if self._state is not _State.CLOSED:
                self._generation += 1
                logger.info("[RedisBreaker] probe succeeded → CLOSED")
            self._consecutive_failures = 0
            self._state = _State.CLOSED

    def record_failure(self, generation: int | None = None) -> None:
        """Bump the failure counter and open the breaker once the threshold trips."""
        with self._lock:
            if generation is not None and generation != self._generation:
                return
            if self._state is _State.OPEN:
                return
            if self._state is _State.HALF_OPEN:
                self._generation += 1
                self._state = _State.OPEN
                self._opened_at = time.monotonic()
                logger.warning(
                    "[RedisBreaker] probe failed → OPEN for %.1fs",
                    self.cooldown_s,
                )
                return

            self._consecutive_failures += 1
            if self._consecutive_failures >= self.failure_threshold:
                self._generation += 1
                self._state = _State.OPEN
                self._opened_at = time.monotonic()
                logger.warning(
                    "[RedisBreaker] %d consecutive failures → OPEN for %.1fs",
                    self._consecutive_failures,
                    self.cooldown_s,
                )

    def snapshot(self) -> dict:
        """Return a JSON-friendly view for /health and observability tooling."""
        with self._lock:
            remaining = 0.0
            if self._state is _State.OPEN:
                remaining = max(0.0, self.cooldown_s - (time.monotonic() - self._opened_at))
            return {
                "state": self._state.value,
                "consecutive_failures": self._consecutive_failures,
                "failure_threshold": self.failure_threshold,
                "cooldown_s": self.cooldown_s,
                "open_remaining_s": round(remaining, 2),
            }


# ----------------------------------------------------------------------
# Process-wide singleton
# ----------------------------------------------------------------------
_BREAKER_ENABLED = _env_bool("REDIS_CIRCUIT_BREAKER", True)
_BREAKER_FAILURE_THRESHOLD = _env_int("REDIS_CB_FAILURE_THRESHOLD", 5)
_BREAKER_COOLDOWN_S = _env_float("REDIS_CB_COOLDOWN_S", 10.0)
_BREAKER_INIT_LOCK = threading.Lock()


class _BreakerState:
    """Process-wide circuit breaker singleton holder."""

    instance: Optional[RedisCircuitBreaker] = None


def get_breaker() -> RedisCircuitBreaker:
    """Lazy-init the per-process singleton using import-time configuration."""
    if _BreakerState.instance is not None:
        return _BreakerState.instance
    with _BREAKER_INIT_LOCK:
        if _BreakerState.instance is None:
            _BreakerState.instance = RedisCircuitBreaker(
                failure_threshold=_BREAKER_FAILURE_THRESHOLD,
                cooldown_s=_BREAKER_COOLDOWN_S,
            )
    return _BreakerState.instance


def is_breaker_enabled() -> bool:
    """Whether retry decorators should consult the breaker at all."""
    return _BREAKER_ENABLED


def breaker_snapshot() -> dict:
    """Public helper used by the health endpoint."""
    snap = get_breaker().snapshot()
    snap["enabled"] = _BREAKER_ENABLED
    return snap
