"""
Retry policy for the synchronous Redis client.
==============================================

Each error class is retried by exactly one layer:

* Connection errors — the redis-py client itself (``build_client_retry``),
  with exponential backoff, so every caller is covered, including code that
  uses the raw client.
* Timeouts — ``with_retry`` only, and only for idempotent commands: a
  timed-out ``INCR`` / ``RPUSH`` / ``SET NX`` may already have been applied.

``with_retry`` also feeds the per-process circuit breaker.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import time
from functools import wraps
from typing import Any, Callable

from redis.backoff import ExponentialBackoff
from redis.exceptions import ConnectionError as RedisPyConnectionError
from redis.exceptions import TimeoutError as RedisPyTimeoutError
from redis.retry import Retry

from services.redis.redis_circuit_breaker import get_breaker, is_breaker_enabled
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

RETRY_MAX_ATTEMPTS = 3
RETRY_BASE_DELAY = 0.1  # seconds


def build_client_retry() -> Retry:
    """Client-level retry: reconnect on connection errors only, never on timeouts."""
    return Retry(
        ExponentialBackoff(cap=1.0, base=RETRY_BASE_DELAY),
        retries=2,
        supported_errors=(RedisPyConnectionError,),
    )


def with_retry(operation_name: str, default_return: Any = None, *, idempotent: bool = True):
    """
    Decorator for Redis operations: timeout retries, breaker, fail-soft default.

    Args:
        operation_name: Name for logging (e.g., "SET", "GET")
        default_return: Value to return when the call fails
        idempotent: Whether a timed-out call is safe to repeat
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # G8: short-circuit when the per-process breaker is OPEN so a
            # downed Redis cannot multiply tail latency by the worker count.
            breaker = get_breaker() if is_breaker_enabled() else None
            if breaker is not None and not breaker.allow_request():
                return default_return

            last_error = None
            for attempt in range(RETRY_MAX_ATTEMPTS):
                try:
                    result = func(*args, **kwargs)
                    if breaker is not None:
                        breaker.record_success()
                    return result
                except RedisPyConnectionError as e:
                    last_error = e
                    break
                except RedisPyTimeoutError as e:
                    last_error = e
                    if not idempotent or attempt >= RETRY_MAX_ATTEMPTS - 1:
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
                    # Non-retryable error (data type mismatch, etc.)
                    logger.warning("[Redis] %s failed: %s", operation_name, e)
                    return default_return

            if breaker is not None:
                breaker.record_failure()
            logger.warning(
                "[Redis] %s failed: %s",
                operation_name,
                last_error,
            )
            return default_return

        return wrapper

    return decorator
