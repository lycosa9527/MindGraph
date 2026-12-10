"""Tool schemas and dispatch for the typed Kitty agent loop.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from fastapi import WebSocket

from services.diagram.mindmap_identity import (
    identity_aliases,
    migrate_mindmap_diagram_payload,
    read_mindmap_uid,
)
from services.diagram.mindmap_location import is_leftover_mindmap_branch_id
from services.diagram.thinking_map_identity import (
    migrate_thinking_map_diagram_payload,
    thinking_map_identity_aliases,
)
from services.diagram.thinking_map_patterns import (
    is_any_thinking_map_leftover_id,
    is_leftover_thinking_map_id,
    is_thinking_map_diagram_type,
    normalize_diagram_type,
)
from services.diagram_edit.types import ToolResult
from services.diagram_edit.transport.kitty_ws import MULTI_STEP_SUPPRESS_DIAGRAM_CHAT_KEY
from services.kitty.ack.ack_emit import emit_user_ack
from services.kitty.ack.ack_library import render_ack, render_ack_for_command, render_clarify_options_ack
from services.kitty.ack.ack_slots import enrich_ack_session_context
from services.kitty.adapters.diagram_command import apply_kitty_legacy_diagram_command
from services.kitty.audio.session_bridge import interrupt_kitty_tts
from services.kitty.agent_loop.messages import LoopMode, read_diagram_tool_schema
from services.kitty.agent_loop.intent_clarify import (
    arm_pending_intent_slot,
    ask_followup_text,
    persist_armed_intent_slot,
    rewrite_valueless_edit_to_followup,
)
from services.kitty.agent_loop.results import (
    arm_pending_autocomplete,
    autocomplete_started_content,
    mark_stacked_progress_pending,
    tool_result_content,
    ui_result_content,
)
from services.kitty.routing.stacked_job import utterance_has_stacked_job
from services.kitty.context.messaging import (
    resolve_voice_interaction_language,
    resolve_voice_output_language,
    send_kitty_ws_action,
)
from services.kitty.diagram.hub_bridge import try_sync_voice_diagram_to_hub
from services.kitty.infra.desktop.kitty_desktop_wake_fanout import publish_kitty_selection_update
from services.kitty.infra.desktop.kitty_voice_command_fanout import fanout_voice_command_from_session
from services.kitty.agent_loop.explain_tools import dispatch_explain_node
from services.kitty.agent_loop.preference_tools import dispatch_preference_action
from services.kitty.agent_loop.author_spec import (
    author_spec_tool_schema,
    dispatch_author_spec,
)
from services.kitty.agent_loop.ui_tools import build_ui_diagram_tools, ui_tool_call_to_command
from services.kitty.routing.command_grounding import (
    GROUNDED_ACTIONS,
    UNGROUNDED_ERROR,
    apply_command_grounding,
)
from services.kitty.routing.diagram_agent_context import enrich_node_action_command
from services.kitty.routing.node_action_library import (
    build_node_action_tools,
    command_from_tool_call,
    render_diagram_snapshot_block,
)
from services.kitty.routing.one_sentence_edit_helpers import is_verified_edit_diagram_type
from services.kitty.infra.bootstrap.kitty_diagram_vocabulary import (
    normalize_voice_desktop_canvas_diagram_type,
)
from services.kitty.routing.open_desktop_canvas import execute_open_desktop_canvas_library_draft
from services.kitty.routing.pending_branch_autocomplete import (
    created_node_id_from_applied_ops,
    emit_auto_complete_branch,
    maybe_start_background_branch_autocomplete,
)
from services.kitty.routing.pending_clarify_options import (
    arm_pending_clarify_options,
    clarify_option_labels,
    persist_armed_pending_clarify,
)
from services.kitty.session.runtime_state import voice_sessions

STRUCTURAL_ACTIONS = frozenset(
    {
        "update_center",
        "update_node",
        "add_node",
        "delete_node",
    }
)
IDENTITY_REQUIRED_ACTIONS = frozenset(
    {
        "update_node",
        "delete_node",
        "auto_complete_branch",
        "select_node",
        "explain_node",
    }
)
_OMNI_UI_NAMES = frozenset(
    {
        "select_node",
        "explain_node",
        "ask_mindmate",
        "open_panel",
        "close_panel",
        "open_desktop_canvas",
    }
)
# Whole-map auto_complete stays in edit for “改主题再补完整图” / five-maps coverage.
EDIT_LOOP_TOOL_NAMES = frozenset(
    {
        "read_diagram",
        "diagram.update_center",
        "diagram.add_node",
        "diagram.update_node",
        "diagram.delete_node",
        "node_action.clarify_options",
        "node_action.auto_complete_branch",
        "node_action.auto_complete",
        "node_action.explain_node",
        "node_action.set_content_level",
        "node_action.set_branch_numbering",
        "author_spec",
    }
)


@dataclass(slots=True)
class ToolDispatchResult:
    """Outcome of one tool execution."""

    payload: Dict[str, Any]
    action: str
    stop_clarify: bool = False
    stop_nonretryable: bool = False
    stop_after: bool = False
    mutated: bool = False


def _schema_name(item: Dict[str, Any]) -> str:
    fn = item.get("function")
    if not isinstance(fn, dict):
        return ""
    name = fn.get("name")
    return name.strip() if isinstance(name, str) else ""


def loop_tool_schemas(mode: LoopMode = "general") -> List[Dict[str, Any]]:
    """Edit: read + structural + clarify + fill. General also offers canvas UI tools."""
    schemas = list(build_node_action_tools())
    schemas.append(read_diagram_tool_schema())
    schemas.append(author_spec_tool_schema())
    if mode == "edit":
        return [item for item in schemas if _schema_name(item) in EDIT_LOOP_TOOL_NAMES]
    for item in build_ui_diagram_tools():
        name = _schema_name(item)
        if name in _OMNI_UI_NAMES:
            schemas.append(item)
    return schemas


def map_tool_call_to_command(name: str, arguments_json: str) -> Dict[str, Any]:
    """Map a loop tool name to a legacy command dict."""
    if name == "read_diagram":
        return {"action": "read_diagram", "confidence": 1.0}
    if name.startswith("diagram.") or name.startswith("node_action."):
        return command_from_tool_call(name, arguments_json)
    return ui_tool_call_to_command(name, arguments_json)


def _diagram_type_from_context(session_context: Dict[str, Any]) -> str:
    raw = session_context.get("diagram_type")
    if isinstance(raw, str) and raw.strip():
        return normalize_diagram_type(raw)
    diagram_data = session_context.get("diagram_data")
    if isinstance(diagram_data, dict):
        nested = diagram_data.get("diagram_type")
        if isinstance(nested, str):
            return normalize_diagram_type(nested)
    return ""


def ensure_live_mindmap_identity(session_context: Dict[str, Any]) -> None:
    """Rewrite leftover invented live ids to UUID before targeting."""
    diagram_data = session_context.get("diagram_data")
    if not isinstance(diagram_data, dict):
        return
    diagram_type = _diagram_type_from_context(session_context)
    if is_thinking_map_diagram_type(diagram_type):
        migrate_thinking_map_diagram_payload(diagram_data, diagram_type)
        return
    migrate_mindmap_diagram_payload(diagram_data)


def _aliases_from_context(session_context: Dict[str, Any]) -> Dict[str, str]:
    diagram_data = session_context.get("diagram_data")
    if not isinstance(diagram_data, dict):
        return {}
    nodes_raw = diagram_data.get("nodes")
    typed = [node for node in nodes_raw if isinstance(node, dict)] if isinstance(nodes_raw, list) else []
    if not typed:
        return {}
    aliases = identity_aliases(typed)
    diagram_type = _diagram_type_from_context(session_context)
    if is_thinking_map_diagram_type(diagram_type):
        aliases.update(thinking_map_identity_aliases(diagram_type, typed))
    for node in typed:
        node_id = node.get("id")
        uid = read_mindmap_uid(node)
        if (
            isinstance(node_id, str)
            and is_leftover_mindmap_branch_id(node_id)
            and uid
            and not is_leftover_mindmap_branch_id(uid)
        ):
            aliases[node_id] = uid
            aliases[uid] = uid
            data = node.get("data")
            if isinstance(data, dict):
                legacy = data.get("mindMapLegacyId")
                if isinstance(legacy, str) and legacy.strip():
                    aliases[legacy.strip()] = uid
    return aliases


def leftover_live_key(
    command: Dict[str, Any],
    session_context: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Return leftover invented id when used as a live key (aliases are allowed)."""
    action = str(command.get("action") or "")
    if action not in IDENTITY_REQUIRED_ACTIONS:
        return None
    context = session_context or {}
    aliases = _aliases_from_context(context)
    diagram_type = _diagram_type_from_context(context)

    def _is_leftover(text: str) -> bool:
        return (
            is_leftover_mindmap_branch_id(text)
            or is_leftover_thinking_map_id(diagram_type, text)
            or is_any_thinking_map_leftover_id(text)
        )

    def _unaliased_leftover(raw: Any) -> Optional[str]:
        if not isinstance(raw, str) or not raw.strip():
            return None
        text = raw.strip()
        if not _is_leftover(text):
            return None
        mapped = aliases.get(text)
        if isinstance(mapped, str) and mapped.strip() and not _is_leftover(mapped):
            return None
        return text

    leftover_id = _unaliased_leftover(command.get("node_id"))
    if leftover_id:
        return leftover_id
    node_id = command.get("node_id")
    if isinstance(node_id, str) and node_id.strip() and not _is_leftover(node_id.strip()):
        return None
    for key in ("node_identifier", "target"):
        leftover = _unaliased_leftover(command.get(key))
        if leftover:
            return leftover
    return None


def _session_scope(voice_session_id: str) -> str:
    session = voice_sessions.get(voice_session_id) or {}
    raw = session.get("diagram_session_id")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return ""


def _session_user_id(voice_session_id: str) -> Optional[int]:
    session = voice_sessions.get(voice_session_id) or {}
    raw = session.get("user_id")
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


async def dispatch_loop_tool(
    websocket: WebSocket,
    voice_session_id: str,
    *,
    name: str,
    arguments_json: str,
    session_context: Dict[str, Any],
    diagram_type: str,
    command_text: str,
    verify_required: bool,
    grounding_source: str = "",
) -> ToolDispatchResult:
    """Resolve identity, then Bus / UI / clarify. Never fake structural applied."""
    if name == "author_spec":
        payload = await dispatch_author_spec(
            voice_session_id,
            arguments_json=arguments_json,
            lang=resolve_voice_interaction_language(session_context),
            output_language=resolve_voice_output_language(session_context),
        )
        return ToolDispatchResult(
            payload=payload,
            action="author_spec",
            stop_after=True,
            mutated=str(payload.get("status") or "") == "ok",
        )
    command = map_tool_call_to_command(name, arguments_json)
    return await dispatch_prepared_command(
        websocket,
        voice_session_id,
        command=command,
        session_context=session_context,
        diagram_type=diagram_type,
        command_text=command_text,
        verify_required=verify_required,
        grounding_source=grounding_source,
    )


async def dispatch_prepared_command(
    websocket: WebSocket,
    voice_session_id: str,
    *,
    command: Dict[str, Any],
    session_context: Dict[str, Any],
    diagram_type: str,
    command_text: str,
    verify_required: bool,
    grounding_source: str = "",
    skip_ack: bool = False,
    skip_background_autocomplete: bool = False,
) -> ToolDispatchResult:
    """Dispatch an already-mapped legacy command (identity resolve first)."""
    ensure_live_mindmap_identity(session_context)
    leftover = leftover_live_key(command, session_context)
    command = enrich_node_action_command(command, session_context)
    lang = resolve_voice_interaction_language(session_context)
    command = rewrite_valueless_edit_to_followup(command, lang=lang)
    action = str(command.get("action") or "")

    if action == "read_diagram":
        snapshot = render_diagram_snapshot_block(
            session_context,
            diagram_type=diagram_type,
            lang="en" if lang == "en" else "zh",
        )
        return ToolDispatchResult(
            payload=ui_result_content(status="ok", action="read_diagram", extra={"snapshot": snapshot}),
            action="read_diagram",
        )

    if leftover:
        rejected = action or "unknown"
        return ToolDispatchResult(
            payload=ui_result_content(
                status="failed",
                action=rejected,
                message="leftover branch-* is not a live node id",
                extra={"error_code": "not_parsed", "node_id": leftover},
            ),
            action=rejected,
        )

    if action == "ask_followup":
        live = voice_sessions.get(voice_session_id)
        live_dict = live if isinstance(live, dict) else None
        armed = arm_pending_intent_slot(live_dict, command)
        if armed:
            await persist_armed_intent_slot(live_dict)
        prompt = ask_followup_text(command, lang=lang)
        await emit_user_ack(
            websocket,
            voice_session_id,
            prompt,
            one_sentence_action="ask_followup",
            one_sentence_outcome="executed",
            one_sentence_user_text=command_text,
        )
        return ToolDispatchResult(
            payload=ui_result_content(
                status="ok",
                action="ask_followup",
                extra={"armed": armed},
            ),
            action="ask_followup",
            stop_clarify=True,
        )

    if action == "clarify_options":
        live = voice_sessions.get(voice_session_id)
        live_dict = live if isinstance(live, dict) else None
        armed = arm_pending_clarify_options(live_dict, command)
        if armed:
            await persist_armed_pending_clarify(live_dict)
        ack_text = render_clarify_options_ack(command, lang=lang)
        await emit_user_ack(
            websocket,
            voice_session_id,
            ack_text,
            one_sentence_action="clarify_options",
            one_sentence_outcome="executed",
            one_sentence_user_text=command_text,
            clarify_question=str(command.get("question") or "") or None,
            clarify_options=clarify_option_labels(command) or None,
        )
        return ToolDispatchResult(
            payload=ui_result_content(
                status="ok",
                action="clarify_options",
                extra={"armed": armed},
            ),
            action="clarify_options",
            stop_clarify=True,
        )

    if action in GROUNDED_ACTIONS:
        decision = apply_command_grounding(
            command,
            user_text=command_text,
            session_context=session_context,
            source=grounding_source,
        )
        if not decision.allowed:
            return ToolDispatchResult(
                payload=ui_result_content(
                    status="rejected",
                    action=action,
                    extra={"error_code": UNGROUNDED_ERROR, "reason": decision.reason},
                ),
                action=action,
            )

    if action in STRUCTURAL_ACTIONS:
        return await _dispatch_structural(
            websocket,
            voice_session_id,
            command=command,
            session_context=session_context,
            diagram_type=diagram_type,
            verify_required=verify_required,
            lang=lang,
            command_text=command_text,
            grounding_source=grounding_source,
            skip_ack=skip_ack,
            skip_background_autocomplete=skip_background_autocomplete,
        )

    return await _dispatch_ui(
        websocket,
        voice_session_id,
        command=command,
        session_context=session_context,
        command_text=command_text,
        lang=lang,
    )


async def _dispatch_structural(
    websocket: WebSocket,
    voice_session_id: str,
    *,
    command: Dict[str, Any],
    session_context: Dict[str, Any],
    diagram_type: str,
    verify_required: bool,
    lang: str,
    command_text: str,
    grounding_source: str = "",
    skip_ack: bool = False,
    skip_background_autocomplete: bool = False,
) -> ToolDispatchResult:
    """Apply one structural command through the DiagramCommandBus."""
    action = str(command.get("action") or "")
    scope = _session_scope(voice_session_id)
    if not scope:
        payload = ui_result_content(
            status="rejected",
            action=action,
            extra={"error_code": "no_owner"},
        )
        return ToolDispatchResult(payload=payload, action=action, stop_nonretryable=True)

    use_verify = verify_required and is_verified_edit_diagram_type(diagram_type)
    live = voice_sessions.get(voice_session_id)
    ack_ctx = enrich_ack_session_context(
        session_context,
        live if isinstance(live, dict) else None,
        diagram_type=diagram_type,
        command_text=command_text,
    )
    stacked = utterance_has_stacked_job(command_text)
    live_before_apply = voice_sessions.get(voice_session_id)
    if isinstance(live_before_apply, dict) and not skip_ack:
        live_before_apply[MULTI_STEP_SUPPRESS_DIAGRAM_CHAT_KEY] = True
    try:
        bus_result = await apply_kitty_legacy_diagram_command(
            websocket,
            voice_session_id,
            command,
            session_context,
            scope=scope,
            diagram_type=diagram_type,
            user_id=_session_user_id(voice_session_id),
            verify_required=use_verify,
            user_text=command_text,
            grounding_source=grounding_source,
        )
    finally:
        live_clear = voice_sessions.get(voice_session_id)
        if isinstance(live_clear, dict) and not skip_ack and not stacked:
            live_clear.pop(MULTI_STEP_SUPPRESS_DIAGRAM_CHAT_KEY, None)
    tool_result: ToolResult = bus_result.tool_result
    payload = tool_result_content(tool_result)
    error_code = tool_result.error_code
    mutated = tool_result.status == "applied"
    stop_after = False
    if mutated and action == "add_node" and not skip_background_autocomplete:
        stop_after = await maybe_start_background_branch_autocomplete(
            websocket,
            voice_session_id,
            command,
            ack_ctx,
            command_text=command_text,
            node_id=created_node_id_from_applied_ops(tool_result.applied_ops),
        )
    if not mutated:
        await interrupt_kitty_tts(voice_session_id)
        fail_text = render_ack("diagram.execute_failed", lang=lang)
        if fail_text:
            await emit_user_ack(
                websocket,
                voice_session_id,
                fail_text,
                one_sentence_action=action,
                one_sentence_outcome="failed",
                one_sentence_user_text=command_text,
            )
    elif not skip_ack:
        ack_text = render_ack_for_command(action, command, ack_ctx, lang=lang, phase="done")
        if ack_text:
            live_ack = voice_sessions.get(voice_session_id)
            if stacked:
                mark_stacked_progress_pending(
                    live_ack if isinstance(live_ack, dict) else None,
                    action=action,
                    text=ack_text,
                )
            await emit_user_ack(
                websocket,
                voice_session_id,
                ack_text,
                one_sentence_action=action,
                one_sentence_outcome="executed",
                one_sentence_user_text=command_text,
                reply_kind="progress" if stacked else "final",
            )
    return ToolDispatchResult(
        payload=payload,
        action=action,
        mutated=mutated,
        stop_after=stop_after,
        stop_nonretryable=not mutated
        or error_code in {"access_denied", "no_owner", "collab_active", "busy_llm_generating"},
    )


async def _dispatch_ui(
    websocket: WebSocket,
    voice_session_id: str,
    *,
    command: Dict[str, Any],
    session_context: Dict[str, Any],
    command_text: str,
    lang: str,
) -> ToolDispatchResult:
    """Canvas / panel actions that are not structural ExpectedEffect verifies."""
    preference = await dispatch_preference_action(
        websocket,
        voice_session_id,
        command=command,
        session_context=session_context,
        command_text=command_text,
        lang=lang,
    )
    if preference is not None:
        payload = preference["payload"]
        status = str(payload.get("status") or "") if isinstance(payload, dict) else ""
        return ToolDispatchResult(
            payload=payload,
            action=str(preference.get("action") or ""),
            mutated=status == "ok",
            stop_nonretryable=bool(preference.get("stop_nonretryable")),
        )
    explained = await dispatch_explain_node(
        websocket,
        voice_session_id,
        command=command,
        command_text=command_text,
        lang=lang,
    )
    if explained is not None:
        payload = explained["payload"]
        status = str(payload.get("status") or "") if isinstance(payload, dict) else ""
        return ToolDispatchResult(
            payload=payload,
            action=str(explained.get("action") or ""),
            mutated=status == "ok",
            stop_after=bool(explained.get("stop_after")),
            stop_nonretryable=bool(explained.get("stop_nonretryable")),
        )
    action = str(command.get("action") or "")
    if action == "auto_complete":
        params: dict[str, Any] = {}
        topic_raw = command.get("topic")
        if isinstance(topic_raw, str) and topic_raw.strip():
            params["topic"] = topic_raw.strip()
        if command.get("is_learning_sheet") is True:
            params["is_learning_sheet"] = True
        sent = await send_kitty_ws_action(
            websocket,
            voice_session_id,
            {"type": "action", "action": "auto_complete", "params": params},
        )
        await fanout_voice_command_from_session(voice_session_id, "auto_complete")
        if sent:
            await emit_user_ack(
                websocket,
                voice_session_id,
                render_ack("ui.auto_complete", lang=lang),
                reply_kind="progress",
            )
            live = voice_sessions.get(voice_session_id)
            arm_pending_autocomplete(
                live if isinstance(live, dict) else None,
                action=action,
            )
            return ToolDispatchResult(
                payload=autocomplete_started_content(action=action),
                action=action,
                stop_after=True,
            )
        await emit_user_ack(websocket, voice_session_id, render_ack("ui.auto_complete.failed", lang=lang))
        return ToolDispatchResult(
            payload=ui_result_content(status="failed", action=action),
            action=action,
            stop_nonretryable=True,
        )

    if action == "auto_complete_branch":
        target_raw = command.get("target") or command.get("node_label") or command.get("text")
        target = str(target_raw).strip() if isinstance(target_raw, str) else ""
        node_id_raw = command.get("node_id")
        node_id = str(node_id_raw).strip() if isinstance(node_id_raw, str) else ""
        sent = await emit_auto_complete_branch(
            websocket,
            voice_session_id,
            target,
            command_text=command_text,
            lang=lang,
            node_id=node_id or None,
        )
        if sent:
            live = voice_sessions.get(voice_session_id)
            arm_pending_autocomplete(
                live if isinstance(live, dict) else None,
                action=action,
                node_id=node_id or None,
                target=target or None,
            )
            return ToolDispatchResult(
                payload=autocomplete_started_content(
                    action=action,
                    node_id=node_id or None,
                    target=target or None,
                ),
                action=action,
                stop_after=True,
            )
        return ToolDispatchResult(
            payload=ui_result_content(
                status="failed",
                action=action,
                extra={"node_id": node_id or None, "target": target},
            ),
            action=action,
            stop_nonretryable=True,
        )

    if action == "open_desktop_canvas":
        user_id = _session_user_id(voice_session_id)
        raw_slug = command.get("diagram_type")
        slug = normalize_voice_desktop_canvas_diagram_type(raw_slug if isinstance(raw_slug, str) else None)
        if user_id is None or slug is None:
            return ToolDispatchResult(
                payload=ui_result_content(status="failed", action=action, extra={"error_code": "not_parsed"}),
                action=action,
            )
        executed, fail_reason = await execute_open_desktop_canvas_library_draft(
            websocket=websocket,
            voice_session_id=voice_session_id,
            user_id=user_id,
            slug=slug,
            command=command,
            lang=lang,
            organization_id=None,
        )
        extra: Dict[str, Any] = {}
        if fail_reason:
            extra["message"] = fail_reason
        return ToolDispatchResult(
            payload=ui_result_content(status="ok" if executed else "failed", action=action, extra=extra or None),
            action=action,
        )

    if action == "select_node":
        node_id = command.get("node_id")
        if not isinstance(node_id, str) or not node_id.strip():
            return ToolDispatchResult(
                payload=ui_result_content(status="failed", action=action, extra={"error_code": "not_parsed"}),
                action=action,
            )
        resolved = node_id.strip()
        session_row = voice_sessions.get(voice_session_id)
        if isinstance(session_row, dict):
            ctx = dict(session_row.get("context") or {})
            ctx["selected_nodes"] = [resolved]
            diagram_data = ctx.get("diagram_data")
            if not isinstance(diagram_data, dict):
                diagram_data = {}
                ctx["diagram_data"] = diagram_data
            diagram_data["selected_nodes"] = [resolved]
            session_row["context"] = ctx
            await try_sync_voice_diagram_to_hub(voice_session_id)
            user_id = _session_user_id(voice_session_id)
            scope = _session_scope(voice_session_id)
            if user_id is not None and scope:
                await publish_kitty_selection_update(user_id, scope, [resolved])
        await send_kitty_ws_action(
            websocket,
            voice_session_id,
            {"type": "action", "action": "select_node", "params": {"node_id": resolved}},
        )
        return ToolDispatchResult(
            payload=ui_result_content(status="ok", action=action, extra={"node_id": resolved}),
            action=action,
        )

    ws_action = _ui_ws_action(action, command)
    if ws_action is None:
        return ToolDispatchResult(
            payload=ui_result_content(status="failed", action=action or "unknown", extra={"error_code": "not_parsed"}),
            action=action or "unknown",
        )
    await send_kitty_ws_action(websocket, voice_session_id, ws_action)
    await fanout_voice_command_from_session(voice_session_id, str(ws_action.get("action") or action))
    return ToolDispatchResult(
        payload=ui_result_content(status="ok", action=action),
        action=action,
    )


def _ui_ws_action(action: str, command: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Map leftover UI actions to a canvas WS payload."""
    if action in {"open_mindmate", "open_thinkguide"}:
        return {"type": "action", "action": "open_mindmate", "params": {}}
    if action in {"close_mindmate", "close_thinkguide"}:
        return {"type": "action", "action": "close_mindmate", "params": {}}
    if action == "open_panel":
        panel = str(command.get("target") or "").strip().lower()
        if panel in {"mindmate", "thinkguide"}:
            return {"type": "action", "action": "open_mindmate", "params": {}}
        if panel == "ai_brainstorm":
            return {"type": "action", "action": "open_ai_brainstorm", "params": {}}
        return None
    if action == "close_panel":
        panel = str(command.get("target") or "").strip().lower()
        if panel in {"mindmate", "thinkguide"}:
            return {"type": "action", "action": "close_mindmate", "params": {}}
        if panel == "ai_brainstorm":
            return {"type": "action", "action": "close_ai_brainstorm", "params": {}}
        return {"type": "action", "action": "close_all_panels", "params": {}}
    if action == "open_ai_brainstorm":
        return {"type": "action", "action": "open_ai_brainstorm", "params": {}}
    if action == "close_ai_brainstorm":
        return {"type": "action", "action": "close_ai_brainstorm", "params": {}}
    if action == "close_all_panels":
        return {"type": "action", "action": "close_all_panels", "params": {}}
    if action in {"ask_mindmate", "ask_thinkguide"}:
        message = command.get("target") or command.get("message")
        if isinstance(message, str) and message.strip():
            return {"type": "action", "action": "ask_mindmate", "params": {"message": message.strip()}}
        return None
    if action == "start_inline_recommendations":
        params: Dict[str, Any] = {}
        node_id = command.get("node_id")
        if isinstance(node_id, str) and node_id.strip():
            params["node_id"] = node_id.strip()
        return {"type": "action", "action": "start_inline_recommendations", "params": params}
    if action == "add_node_with_recommendations":
        params = {}
        seed = command.get("target")
        if isinstance(seed, str) and seed.strip():
            params["text"] = seed.strip()
        return {"type": "action", "action": "add_node_with_recommendations", "params": params}
    if action == "explain_node":
        explain_params: Dict[str, Any] = {}
        node_id = command.get("node_id")
        if isinstance(node_id, str) and node_id.strip():
            explain_params["node_id"] = node_id.strip()
        label = command.get("target") or command.get("node_label")
        if isinstance(label, str) and label.strip():
            explain_params["node_label"] = label.strip()
        return {"type": "action", "action": "explain_node", "params": explain_params}
    return None
