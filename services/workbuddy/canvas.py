"""Apply WorkBuddy canvas commands on the live owner.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from services.kitty.context.messaging import send_kitty_ws_action
from services.kitty.infra.desktop.kitty_desktop_wake_fanout import publish_kitty_canvas_action
from services.kitty.session.canvas_owner import canvas_owner_available
from services.workbuddy.command_ack import (
    abandon_command,
    new_command_id,
    register_command,
    wait_for_command_ack,
)
from services.workbuddy.owner import (
    CanvasOwnerBinding,
    live_diagram_snapshot,
    wait_for_canvas_owner,
)

logger = logging.getLogger(__name__)


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _ack_live_snapshot(ack: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Prefer the owner tab snapshot so mutation replies keep node ids and roles."""
    raw = ack.get("snapshot")
    if isinstance(raw, dict) and isinstance(raw.get("nodes"), list):
        return raw
    result = ack.get("result")
    if isinstance(result, dict) and isinstance(result.get("nodes"), list):
        return result
    return None


async def require_owner(user_id: int, scope: str) -> tuple[Optional[CanvasOwnerBinding], str]:
    """Wait for the canvas owner or return a no_owner error payload."""
    cleaned = (scope or "").strip()
    if not cleaned:
        logger.warning("[WorkBuddy] missing canvas scope user=%s", user_id)
        return None, _json({"ok": False, "error": "missing_scope"})
    binding = await wait_for_canvas_owner(user_id, cleaned)
    if binding is None:
        present = await canvas_owner_available(user_id, cleaned)
        logger.warning(
            "[WorkBuddy] no_owner user=%s scope=%s present_elsewhere=%s",
            user_id,
            cleaned,
            present,
        )
        return None, _json(
            {
                "ok": False,
                "error": "no_owner",
                "owner_present_elsewhere": present,
                "hint": "Open the MindGraph canvas in the WorkBuddy browser, then retry.",
            }
        )
    return binding, ""


async def apply_canvas_command(
    user_id: int,
    scope: str,
    command: str,
    params: Optional[dict[str, Any]] = None,
    *,
    timeout_sec: float = 20.0,
) -> str:
    """Send a native canvas command to the owner tab and wait for ack."""
    binding, error = await require_owner(user_id, scope)
    if binding is None:
        return error
    name = (command or "").strip()
    if not name:
        logger.warning("[WorkBuddy] missing canvas command user=%s scope=%s", user_id, scope)
        return _json({"ok": False, "error": "missing_command"})
    payload = dict(params or {})
    command_id = new_command_id()
    payload["command_id"] = command_id
    register_command(command_id)
    outbound = {
        "type": "action",
        "action": "workbuddy_canvas_command",
        "params": {"command": name, **payload},
    }
    sent = False
    if not binding.is_remote and binding.websocket is not None:
        sent = await send_kitty_ws_action(binding.websocket, binding.voice_session_id, outbound)
    if not sent:
        relayed = await publish_kitty_canvas_action(user_id, binding.scope, outbound)
        if not relayed:
            abandon_command(command_id)
            logger.warning(
                "[WorkBuddy] canvas command undelivered user=%s scope=%s command=%s",
                user_id,
                scope,
                name,
            )
            return _json({"ok": False, "error": "no_owner"})
        logger.info(
            "[WorkBuddy] canvas command relayed user=%s scope=%s command=%s",
            user_id,
            scope,
            name,
        )
    ack = await wait_for_command_ack(command_id, timeout_sec=timeout_sec)
    snapshot = _ack_live_snapshot(ack) if ack is not None else None
    if snapshot is None:
        snapshot = await live_diagram_snapshot(binding)
    if ack is None:
        logger.warning(
            "[WorkBuddy] ack_timeout user=%s scope=%s command=%s command_id=%s",
            user_id,
            scope,
            name,
            command_id,
        )
        return _json(
            {
                "ok": False,
                "error": "ack_timeout",
                "command": name,
                "snapshot": snapshot,
            }
        )
    ok = ack.get("ok") is True or ack.get("verified") is True
    if ok:
        logger.info(
            "[WorkBuddy] canvas command ok user=%s scope=%s command=%s",
            user_id,
            scope,
            name,
        )
    else:
        logger.warning(
            "[WorkBuddy] canvas command failed user=%s scope=%s command=%s error=%s",
            user_id,
            scope,
            name,
            ack.get("error"),
        )
    return _json(
        {
            "ok": ok,
            "command": name,
            "error": ack.get("error"),
            "message": ack.get("message"),
            "result": ack.get("result"),
            "snapshot": snapshot,
        }
    )
