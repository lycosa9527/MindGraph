"""Cross-worker Redis relay for WorkBuddy canvas-command acks.

Pending canvas-command futures are process-local. When the desktop canvas owner
WebSocket lives on another Uvicorn worker, its ``canvas_command_ack`` cannot
complete the future on the MCP worker — publish on the Kitty control channel so
the waiting worker can finish the wait.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any, Optional

from redis.exceptions import RedisError

from config.settings import config
from services.infrastructure.monitoring.ws_metrics import (
    record_kitty_control_message_ignored,
    record_kitty_control_publish_failure,
    record_kitty_control_publish_success,
)
from services.kitty.infra.control.kitty_control_channel import (
    KITTY_CONTROL_PAYLOAD_VERSION,
    get_kitty_control_instance_id,
    kitty_control_channel,
)
from services.kitty.infra.control.kitty_control_secret import get_kitty_control_shared_secret
from services.redis.redis_async_client import get_async_redis
from services.workbuddy.command_ack import complete_command_ack

logger = logging.getLogger(__name__)

KITTY_CONTROL_ACTION_CANVAS_COMMAND_ACK = "canvas_command_ack"
KITTY_CONTROL_REASON_CANVAS_COMMAND_ACK = "canvas_command_ack"


def _sign(scope: str, user_id: int, reason: str) -> Optional[str]:
    """HMAC for a canvas-command ack relay envelope."""
    secret = get_kitty_control_shared_secret()
    if not secret:
        return None
    msg = f"{scope}:{user_id}:{reason}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _auth_ok(envelope: dict[str, Any], *, scope: str, user_id: int, reason: str) -> bool:
    """True when the relay envelope HMAC matches, or DEBUG allows a missing secret."""
    secret = get_kitty_control_shared_secret()
    if not secret:
        return bool(getattr(config, "DEBUG", True))
    token = envelope.get("auth")
    if not isinstance(token, str) or not token:
        return False
    expected = _sign(scope, user_id, reason)
    if expected is None:
        return False
    return hmac.compare_digest(token, expected)


async def publish_command_ack_relay(ack_payload: dict[str, Any]) -> bool:
    """Fan out an orphan ``canvas_command_ack`` so the waiting worker can complete it."""
    command_id = ack_payload.get("command_id")
    if not isinstance(command_id, str) or not command_id.strip():
        return False
    if not getattr(config, "DEBUG", True) and get_kitty_control_shared_secret() is None:
        record_kitty_control_publish_failure()
        return False
    redis = get_async_redis()
    if redis is None:
        record_kitty_control_publish_failure()
        return False
    scope = KITTY_CONTROL_ACTION_CANVAS_COMMAND_ACK
    user_id = 0
    payload: dict[str, Any] = {
        "v": KITTY_CONTROL_PAYLOAD_VERSION,
        "origin": get_kitty_control_instance_id(),
        "action": KITTY_CONTROL_ACTION_CANVAS_COMMAND_ACK,
        "scope": scope,
        "user_id": user_id,
        "reason": KITTY_CONTROL_REASON_CANVAS_COMMAND_ACK,
        "ack": dict(ack_payload),
    }
    auth = _sign(scope, user_id, KITTY_CONTROL_REASON_CANVAS_COMMAND_ACK)
    if auth:
        payload["auth"] = auth
    try:
        await redis.publish(kitty_control_channel(), json.dumps(payload, ensure_ascii=False))
        record_kitty_control_publish_success()
        return True
    except (RedisError, TypeError, ValueError) as exc:
        record_kitty_control_publish_failure()
        logger.warning("[WorkBuddy] canvas ack relay publish failed: %s", exc)
        return False


async def handle_command_ack_relay(envelope: dict[str, Any]) -> bool:
    """Complete a local pending canvas-command future from a relayed ack."""
    if not _auth_ok(
        envelope,
        scope=KITTY_CONTROL_ACTION_CANVAS_COMMAND_ACK,
        user_id=0,
        reason=KITTY_CONTROL_REASON_CANVAS_COMMAND_ACK,
    ):
        record_kitty_control_message_ignored()
        return False
    ack = envelope.get("ack")
    if not isinstance(ack, dict):
        record_kitty_control_message_ignored()
        return False
    matched = complete_command_ack(ack, allow_relay=False)
    if not matched:
        record_kitty_control_message_ignored()
        return False
    command_id = ack.get("command_id")
    logger.info(
        "[WorkBuddy] canvas ack relay matched command_id=%s",
        str(command_id)[:16] if isinstance(command_id, str) else "",
    )
    return True
