"""Chat fan-out publish that keeps Redis connect failures inside the worker.

Managers import the core publisher to avoid the PG NOTIFY cycle. A connect
timeout must not escape as an ASGI crash.
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from services.features.ws_redis_fanout_publish_core import publish_chat_fanout_async
from services.utils.error_types import REDIS_ERRORS
from services.utils.infra_outage_log import (
    is_transient_connect_error,
    log_transient_failure,
    log_transient_recovery,
)


async def publish_chat_fanout_or_defer(
    envelope: Dict[str, Any],
    *,
    logger: logging.Logger,
    outage_key: str,
    deferred_message: str,
    failed_message: str,
    recovered_message: str,
) -> bool:
    """Publish chat fan-out. Return False when Redis publish did not complete."""
    try:
        await publish_chat_fanout_async(envelope)
    except REDIS_ERRORS as exc:
        if is_transient_connect_error(exc):
            log_transient_failure(logger, outage_key, deferred_message, exc)
        else:
            logger.warning(failed_message, exc)
        return False
    log_transient_recovery(logger, outage_key, recovered_message)
    return True
