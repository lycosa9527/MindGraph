"""Dispatch diagram update actions from voice commands.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from typing import Any, Dict

from fastapi import WebSocket

from services.diagram_edit.transport.kitty_ws import verified_edit_extras_pending
from services.kitty.diagram.diagram_add import voice_apply_add_node_action
from services.kitty.diagram.diagram_delete import voice_apply_delete_node_action
from services.kitty.diagram.diagram_handlers import (
    _handle_update_center_action,
    _handle_update_node_action,
)
from services.kitty.diagram.diagram_spec_sync import sync_diagram_data_to_spec_shape
from services.kitty.diagram.hub_bridge import try_sync_voice_diagram_to_hub
from services.kitty.routing.one_sentence_edit_heuristics import normalize_edit_label
from services.kitty.infra.control.kitty_workflow_trace import kitty_wf_log
from services.kitty.session.events import emit_diagram_mutated
from services.kitty.session.runtime_state import logger, voice_sessions


async def execute_diagram_update(
    websocket: WebSocket,
    voice_session_id: str,
    action: str,
    command: Dict[str, Any],
    session_context: Dict[str, Any],
) -> bool:
    """
    Execute a diagram update action (update_center, update_node, add_node, delete_node).
    Returns True if update was executed, False otherwise.

    Verified edits (mutation_id extras stashed) skip server ``try_sync_voice_diagram_to_hub``:
    Hub revision must bump only after the owning client persists Pinia via ``context_update``.
    """
    target = command.get("target")
    if isinstance(target, str):
        cleaned_target = normalize_edit_label(target)
        if cleaned_target:
            target = cleaned_target
    if not (isinstance(target, str) and target.strip()):
        new_text = command.get("new_text")
        if isinstance(new_text, str) and new_text.strip():
            target = normalize_edit_label(new_text) or new_text.strip()
    node_index = command.get("node_index")
    node_identifier = command.get("node_identifier")
    if not (isinstance(node_identifier, str) and node_identifier.strip()):
        node_identifier = target

    try:
        executed = False
        if action == "update_center":
            executed = await _handle_update_center_action(websocket, voice_session_id, command, session_context, target)

        elif action == "update_node":
            new_raw = command.get("new_text")
            apply_text = (
                normalize_edit_label(new_raw) or new_raw.strip()
                if isinstance(new_raw, str) and new_raw.strip()
                else target
            )
            if apply_text:
                executed = await _handle_update_node_action(
                    websocket,
                    voice_session_id,
                    command,
                    session_context,
                    apply_text,
                    node_index,
                    node_identifier,
                )

        elif action == "add_node":
            executed = await voice_apply_add_node_action(websocket, voice_session_id, command, session_context)

        elif action == "delete_node":
            executed = await voice_apply_delete_node_action(
                websocket,
                voice_session_id,
                command,
                session_context,
                target,
                node_index,
                node_identifier,
            )

        else:
            kitty_wf_log(
                "diagram_execute_fail",
                f"unknown action {action}",
                voice_session_id=voice_session_id,
                action=action,
            )
            return False

        palette_only = action == "add_node" and not (isinstance(target, str) and target.strip())
        if executed and not palette_only:
            session = voice_sessions.get(voice_session_id)
            if session:
                ctx = session.get("context") or {}
                diagram_data = dict(ctx.get("diagram_data") or {})
                diagram_type = str(session.get("diagram_type") or diagram_data.get("diagram_type") or "circle_map")
                sync_diagram_data_to_spec_shape(diagram_type, diagram_data)
                ctx["diagram_data"] = diagram_data
                session["context"] = ctx
            await emit_diagram_mutated(
                voice_session_id,
                action=action,
                delta=f"{action} applied",
            )
            if verified_edit_extras_pending(voice_session_id):
                kitty_wf_log(
                    "hub_sync_skip",
                    "verified edit — client Pinia persist owns Hub",
                    voice_session_id=voice_session_id,
                    action=action,
                )
            else:
                await try_sync_voice_diagram_to_hub(voice_session_id)
                kitty_wf_log(
                    "hub_sync",
                    "diagram mutation queued to hub",
                    voice_session_id=voice_session_id,
                    action=action,
                )

        if not executed:
            kitty_wf_log(
                "diagram_execute_fail",
                f"{action} not applied target={target or node_index or '—'}",
                voice_session_id=voice_session_id,
                action=action,
            )
        return executed

    except (ValueError, KeyError, RuntimeError, AttributeError) as e:
        logger.error("Diagram update execution error: %s", e, exc_info=True)
        kitty_wf_log(
            "diagram_execute_fail",
            str(e)[:120],
            voice_session_id=voice_session_id,
            action=action,
        )
        return False
