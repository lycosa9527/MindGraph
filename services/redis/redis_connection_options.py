"""
Shared redis-py connection options for MindGraph.
=================================================

MindGraph targets standard OSS Redis. redis-py 8 treats an unset protocol as
RESP3-capable and, by default, probes ``CLIENT MAINT_NOTIFICATIONS`` (Smart
Client Handoffs for Redis Cloud / Redis Software). OSS servers do not
implement that command, so we disable the probe on sync clients we create.

redis-py 8.0.0 accepts ``maint_notifications_config`` on sync
``redis.connection.AbstractConnection`` but not yet on
``redis.asyncio.connection.AbstractConnection``; async pools must omit the
kwarg until upstream adds parity.

Celery/kombu broker and result-backend pools use RESP2 plus an explicit SCH
disable (see ``config.celery_broker_redis``); they do not need RESP3.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import inspect
import math
import os
from typing import Any
from urllib.parse import urlsplit

from redis.asyncio.connection import AbstractConnection as AsyncAbstractConnection
from redis.maint_notifications import MaintNotificationsConfig

_DISABLED_MAINT_NOTIFICATIONS = MaintNotificationsConfig(enabled=False)

_ASYNC_MAINT_NOTIFICATIONS_SUPPORTED = (
    "maint_notifications_config" in inspect.signature(AsyncAbstractConnection.__init__).parameters
)


def redis_log_endpoint(url: str) -> str:
    """Describe a Redis endpoint without logging userinfo, socket paths or query options."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme == "unix":
            return "unix://[socket]"
        host = parsed.hostname
        if parsed.scheme in {"redis", "rediss"} and host:
            if ":" in host:
                host = f"[{host}]"
            return f"{parsed.scheme}://{host}:{parsed.port or 6379}"
    except ValueError:
        pass
    return "[invalid Redis endpoint]"


def redis_timeout(name: str, default: float = 5.0) -> float:
    """Both pools accept fractional seconds and require bounded, positive timeouts."""
    timeout = float(os.getenv(name, str(default)))
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return timeout


def async_maint_notifications_supported() -> bool:
    """Return True when redis.asyncio connections accept SCH disable kwargs."""
    return _ASYNC_MAINT_NOTIFICATIONS_SUPPORTED


def enable_resp3_default() -> bool:
    """RESP3 is on unless explicitly disabled (Redis 6+ required for HELLO)."""
    return os.getenv("REDIS_RESP3", "true").strip().lower() in {"1", "true", "yes", "on"}


def redis_connection_options() -> dict[str, Any]:
    """Return kwargs for sync ``Redis()`` / ``from_url()`` that skip SCH probing."""
    opts: dict[str, Any] = {"maint_notifications_config": _DISABLED_MAINT_NOTIFICATIONS}
    if enable_resp3_default():
        opts["protocol"] = 3
    else:
        opts["protocol"] = 2
    return opts


def redis_async_connection_options() -> dict[str, Any]:
    """Return kwargs for ``redis.asyncio.from_url()`` when supported by redis-py."""
    if _ASYNC_MAINT_NOTIFICATIONS_SUPPORTED:
        return {"maint_notifications_config": _DISABLED_MAINT_NOTIFICATIONS}
    return {}


def celery_redis_pool_options() -> dict[str, Any]:
    """Return kwargs for Celery/kombu Redis pools (RESP2, no SCH probe)."""
    return {
        "protocol": 2,
        "maint_notifications_config": _DISABLED_MAINT_NOTIFICATIONS,
    }
