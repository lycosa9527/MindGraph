"""Apply WorkBuddy structural edits and canvas commands on the live owner.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from services.agent_hub.diagram_spine.bus import get_diagram_command_bus
from services.agent_hub.diagram_spine.origins import DiagramCommandOrigin
from services.agent_hub.diagram_spine.types import DiagramCommandRequest
from services.kitty.context.messaging import send_kitty_ws_action
from services.kitty.infra.desktop.kitty_desktop_wake_fanout import publish_kitty_canvas_action
from services.kitty.session.canvas_owner import canvas_owner_available
from services.workbuddy.command_ack import (
    abandon_command,
    new_command_id,
    register_command,
    wait_for_command_ack,
)
from services.workbuddy.locks import command_blocked_during_practice
from services.workbuddy.owner import (
    CanvasOwnerBinding,
    live_diagram_snapshot,
    wait_for_canvas_owner,
)
from services.workbuddy.payload import parse_tool_payload

logger = logging.getLogger(__name__)

_STRUCTURAL = {
    "update_center": "update_center",
    "add_node": "add_node",
    "update_node": "update_node",
    "delete_node": "delete_node",
}


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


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


async def _practice_lock_payload(user_id: int, scope: str, command: str) -> Optional[str]:
    """Return a practice_locked payload when drag practice owns the canvas."""
    if not command_blocked_during_practice(command) or command == "read_practice":
        return None
    practice_raw = await apply_canvas_command(
        user_id,
        scope,
        "read_practice",
        timeout_sec=8.0,
    )
    practice = parse_tool_payload(practice_raw)
    result = practice.get("result") if isinstance(practice, dict) else None
    if isinstance(result, dict) and result.get("locked") is True:
        logger.info(
            "[WorkBuddy] practice_locked user=%s scope=%s command=%s",
            user_id,
            scope,
            command,
        )
        return _json(
            {
                "ok": False,
                "error": "practice_locked",
                "message": "Exit drag practice before editing the diagram.",
                "snapshot": practice.get("snapshot"),
            }
        )
    return None


async def apply_structural_edit(
    user_id: int,
    scope: str,
    action: str,
    command: dict[str, Any],
) -> str:
    """Verified add/rename/delete/center on the live canvas."""
    binding, error = await require_owner(user_id, scope)
    if binding is None:
        return error
    locked = await _practice_lock_payload(user_id, scope, action)
    if locked is not None:
        return locked
    legacy_action = _STRUCTURAL.get(action)
    if legacy_action is None:
        logger.warning("[WorkBuddy] unsupported structural action=%s user=%s", action, user_id)
        return _json({"ok": False, "error": "unsupported_tool", "action": action})
    legacy = dict(command)
    legacy["action"] = legacy_action
    request = DiagramCommandRequest(
        voice_session_id=binding.voice_session_id,
        legacy_command=legacy,
        session_context=binding.session_context,
        scope=binding.scope,
        diagram_type=binding.diagram_type,
        user_id=user_id,
        source_agent="workbuddy",
        origin=DiagramCommandOrigin.WORKBUDDY,
        verify_required=binding.diagram_type not in {"concept_map"},
    )
    result = await get_diagram_command_bus().apply(binding.websocket, request)
    snapshot = await live_diagram_snapshot(binding)
    tool = result.tool_result
    ok = tool.status == "applied"
    if ok:
        logger.info(
            "[WorkBuddy] structural applied user=%s scope=%s action=%s",
            user_id,
            scope,
            action,
        )
    else:
        logger.warning(
            "[WorkBuddy] structural failed user=%s scope=%s action=%s status=%s error=%s",
            user_id,
            scope,
            action,
            tool.status,
            tool.error_code,
        )
    return _json(
        {
            "ok": ok,
            "status": tool.status,
            "error": tool.error_code,
            "message": tool.message,
            "applied_ops": tool.applied_ops,
            "snapshot": snapshot,
        }
    )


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
    locked = await _practice_lock_payload(user_id, scope, name)
    if locked is not None:
        return locked
    payload = dict(params or {})
    command_id = new_command_id()
    payload["command_id"] = command_id
    register_command(command_id)
    outbound = {
        "type": "action",
        "action": "workbuddy_canvas_command",
        "params": {"command": name, **payload},
    }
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
