"""Diagram helpers for voice command handling.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any

from services.diagram.mindmap_identity import as_live_mindmap_node_id, identity_aliases
from services.diagram.thinking_map_identity import (
    as_live_thinking_map_node_id,
    thinking_map_identity_aliases,
)
from services.diagram.thinking_map_patterns import is_thinking_map_diagram_type
from services.kitty.routing.one_sentence_edit_heuristics import edit_labels_match

NODE_TARGET_ACTIONS = frozenset(
    {
        "delete_node",
        "select_node",
        "start_inline_recommendations",
        "explain_node",
    }
)


def _voice_node_text(node: object) -> str:
    """Voice node text."""
    if isinstance(node, dict):
        raw = node.get("text") or node.get("label") or ""
        return str(raw).strip()
    if node is None:
        return ""
    return str(node).strip()


def live_context_node_lists(session_context: dict[str, Any]) -> list[list[Any]]:
    """Return populated children and Pinia node lists from a Kitty session."""
    diagram_data = session_context.get("diagram_data")
    if not isinstance(diagram_data, dict):
        return []
    lists: list[list[Any]] = []
    for key in ("children", "nodes"):
        raw = diagram_data.get(key)
        if isinstance(raw, list) and raw:
            lists.append(raw)
    return lists


def cleaned_node_id(raw: object) -> str | None:
    """Return a non-empty node id, or None."""
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def is_mindmap_diagram_type(diagram_type: str | None) -> bool:
    """True when the session is a mind map (UUID identity, never invent branch_N)."""
    return diagram_type in {"mindmap", "mind_map"}


def _aliases_for_diagram(diagram_type: str, typed_nodes: list[dict[str, Any]]) -> dict[str, str]:
    """Identity aliases for mindmap or Thinking Map nodes."""
    if not typed_nodes:
        return {}
    if is_thinking_map_diagram_type(diagram_type):
        return thinking_map_identity_aliases(diagram_type, typed_nodes)
    return identity_aliases(typed_nodes)


def child_node_live_id(node: object, index: int, diagram_type: str) -> str | None:
    """Prefer the child's live canvas id. Never invent leftover slot ids."""
    del index
    if isinstance(node, dict):
        raw = node.get("id")
        if isinstance(raw, str) and raw.strip():
            live = raw.strip()
            if is_mindmap_diagram_type(diagram_type):
                return as_live_mindmap_node_id(live)
            if is_thinking_map_diagram_type(diagram_type):
                return as_live_thinking_map_node_id(diagram_type, live)
            return live
    if is_mindmap_diagram_type(diagram_type) or is_thinking_map_diagram_type(diagram_type):
        return None
    return None


def session_context_child_record(text: str, index: int, diagram_type: str) -> dict[str, Any]:
    """Voice ``children[]`` snapshot. Never invent leftover prefix ids."""
    del diagram_type
    return {"index": index, "text": text}


def typed_node_id_by_unique_label(
    node: object,
    typed_nodes: list[dict[str, Any]],
) -> str | None:
    """Resolve a voice child to a canvas id when the label is unique."""
    text = _voice_node_text(node)
    if not text:
        return None
    hits = [item for item in typed_nodes if _voice_node_text(item) == text]
    if len(hits) != 1:
        return None
    raw = hits[0].get("id")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def resolve_voice_node_reference(
    session_context: dict[str, object],
    diagram_type: str,
    *,
    node_id: str | None = None,
    node_index: int | None = None,
    node_identifier: str | None = None,
    prefer_selected: bool = False,
) -> dict[str, object] | None:
    """
    Resolve ``node_id``, ``node_index``, and ``node_label`` for node-targeting voice commands.

    Falls back to the first ``selected_nodes`` entry when no explicit target is given.
    """
    diagram_data_raw = session_context.get("diagram_data")
    diagram_data: dict[str, Any] = diagram_data_raw if isinstance(diagram_data_raw, dict) else {}
    children_raw = diagram_data.get("children")
    children: list[Any] = children_raw if isinstance(children_raw, list) else []

    selected_raw = session_context.get("selected_nodes")
    if not isinstance(selected_raw, list):
        selected_nodes_raw = diagram_data.get("selected_nodes")
        selected_raw = selected_nodes_raw if isinstance(selected_nodes_raw, list) else []
    selected: list[str] = []
    if isinstance(selected_raw, list):
        selected = [str(item) for item in selected_raw if isinstance(item, str) and item.strip()]

    nodes_raw = diagram_data.get("nodes")
    typed_nodes = [item for item in nodes_raw if isinstance(item, dict)] if isinstance(nodes_raw, list) else []
    aliases = _aliases_for_diagram(diagram_type, typed_nodes)

    if isinstance(node_id, str) and node_id.strip():
        resolved_id = node_id.strip()
        if is_mindmap_diagram_type(diagram_type):
            live = as_live_mindmap_node_id(resolved_id, aliases)
            if live is None:
                return None
            resolved_id = live
        elif is_thinking_map_diagram_type(diagram_type):
            live = as_live_thinking_map_node_id(diagram_type, resolved_id, aliases)
            if live is None:
                return None
            resolved_id = live
        else:
            resolved_id = aliases.get(resolved_id, resolved_id)
        resolved_index: int | None = node_index
        resolved_label = ""
        for idx, node in enumerate(children):
            if isinstance(node, dict) and str(node.get("id") or "") == resolved_id:
                resolved_index = idx
                resolved_label = _voice_node_text(node)
                break
        if not resolved_label:
            for node in typed_nodes:
                if str(node.get("id") or "") == resolved_id:
                    resolved_label = _voice_node_text(node)
                    break
        return {
            "node_id": resolved_id,
            "node_index": resolved_index,
            "node_label": resolved_label,
        }

    if isinstance(node_index, int):
        if 0 <= node_index < len(children):
            node = children[node_index]
            resolved_id = child_node_live_id(node, node_index, diagram_type)
            if not resolved_id:
                resolved_id = typed_node_id_by_unique_label(node, typed_nodes)
            if not resolved_id:
                return None
            return {
                "node_id": str(resolved_id),
                "node_index": node_index,
                "node_label": _voice_node_text(node),
            }
        return None

    ident = (node_identifier or "").strip()
    if ident:
        for idx, node in enumerate(children):
            text = _voice_node_text(node)
            if text and edit_labels_match(ident, text):
                resolved_id = child_node_live_id(node, idx, diagram_type)
                if not resolved_id:
                    resolved_id = typed_node_id_by_unique_label(node, typed_nodes)
                if not resolved_id:
                    continue
                return {
                    "node_id": str(resolved_id),
                    "node_index": idx,
                    "node_label": text,
                }

    if prefer_selected and selected:
        sel_id = selected[0]
        if is_mindmap_diagram_type(diagram_type):
            live = as_live_mindmap_node_id(sel_id, aliases)
            if live is None:
                return None
            sel_id = live
        elif is_thinking_map_diagram_type(diagram_type):
            live = as_live_thinking_map_node_id(diagram_type, sel_id, aliases)
            if live is None:
                return None
            sel_id = live
        else:
            sel_id = aliases.get(sel_id, sel_id)
        for idx, node in enumerate(children):
            if isinstance(node, dict) and str(node.get("id") or "") == sel_id:
                return {
                    "node_id": sel_id,
                    "node_index": idx,
                    "node_label": _voice_node_text(node),
                }
        return {"node_id": sel_id, "node_index": None, "node_label": ""}

    return None
