"""
Retry policy for the synchronous Redis client.
==============================================

Both timeouts and connection drops can follow a successful write. redis-py
retries the entire send/receive operation, so disable implicit replay and
retry only operations explicitly known to be safe in the wrappers.

``with_retry`` also feeds the per-process circuit breaker.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import time
from functools import wraps
from typing import Any, Callable

from redis.backoff import ExponentialBackoff, NoBackoff
from redis.exceptions import AuthenticationError, MaxConnectionsError, ResponseError
from redis.exceptions import ConnectionError as RedisPyConnectionError
from redis.exceptions import TimeoutError as RedisPyTimeoutError
from redis.retry import Retry

from services.redis.redis_circuit_breaker import get_breaker, is_breaker_enabled
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

RETRY_MAX_ATTEMPTS = 3
RETRY_BASE_DELAY = 0.1  # seconds


def build_client_retry() -> Retry:
    """Disable automatic command replay on the shared sync pool."""
    return Retry(NoBackoff(), retries=0)


def retryable_error(error: Exception) -> bool:
    """Avoid multiplying waits on exhausted pools or rejected authentication."""
    # BlockingConnectionPool reports exhaustion as plain ConnectionError.
    if isinstance(error, RedisPyConnectionError) and str(error) == "No connection available.":
        return False
    return not isinstance(error, (AuthenticationError, MaxConnectionsError))


def probe_server_version(client: Any) -> str:
    """Retry only startup's read-only handshake, before any CONFIG writes."""
    retry = Retry(
        ExponentialBackoff(cap=1.0, base=RETRY_BASE_DELAY),
        retries=RETRY_MAX_ATTEMPTS - 1,
        supported_errors=(RedisPyConnectionError,),
    )

    def probe() -> str:
        client.ping()
        return client.info("server").get("redis_version", "unknown")

    return retry.call_with_retry(probe, lambda _: None, is_retryable=retryable_error)


def failure_default(value: Any) -> Any:
    """Never share mutable decorator defaults between callers."""
    return value.copy() if isinstance(value, (list, dict, set)) else value


def unknown_command(error: ResponseError, command: str) -> bool:
    """Only a missing command permits an older-server fallback."""
    message = str(error).lower()
    return "unknown command" in message and command.lower() in message


def with_retry(operation_name: str, default_return: Any = None, *, idempotent: bool = True):
    """
    Decorator for Redis operations: transient retries, breaker, fail-soft default.

    Args:
        operation_name: Name for logging (e.g., "SET", "GET")
        default_return: Value to return when the call fails
        idempotent: Whether a call with a lost reply is safe to repeat
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # G8: short-circuit when the per-process breaker is OPEN so a
            # downed Redis cannot multiply tail latency by the worker count.
            breaker = get_breaker() if is_breaker_enabled() else None
            generation = breaker.acquire() if breaker is not None else None
            if breaker is not None and generation is None:
                return failure_default(default_return)

            last_error = None
            for attempt in range(RETRY_MAX_ATTEMPTS):
                try:
                    result = func(*args, **kwargs)
                    if breaker is not None:
                        breaker.record_success(generation)
                    return result
                except (RedisPyConnectionError, RedisPyTimeoutError) as e:
                    last_error = e
                    if not idempotent or not retryable_error(e) or attempt >= RETRY_MAX_ATTEMPTS - 1:
                        break
                    delay = RETRY_BASE_DELAY * (2**attempt)
                    time.sleep(delay)
                    logger.debug(
                        "[Redis] %s retry %d/%d after %.1fs",
                        operation_name,
                        attempt + 1,
                        RETRY_MAX_ATTEMPTS,
                        delay,
                    )
                except REDIS_ERRORS as e:
                    if breaker is not None and isinstance(e, ResponseError):
                        breaker.record_success(generation)  # Redis answered the probe.
                    logger.warning("[Redis] %s failed: %s", operation_name, e)
                    return failure_default(default_return)

            if breaker is not None:
                breaker.record_failure(generation)
            logger.warning(
                "[Redis] %s failed: %s",
                operation_name,
                last_error,
            )
            return failure_default(default_return)

        return wrapper

    return decorator
