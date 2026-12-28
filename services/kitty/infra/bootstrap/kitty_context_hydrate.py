"""Merge client Kitty VoiceContext with server-side persisted diagram (library id).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import copy
import logging
from typing import Any, Dict, List, Optional, Tuple

from agents.novak_concept_map.legacy_convert import relationships_from_concept_map_spec
from services.diagram.mindmap_identity import migrate_mindmap_diagram_payload
from services.diagram.thinking_map_identity import migrate_thinking_map_diagram_payload
from services.diagram.thinking_map_patterns import is_thinking_map_diagram_type
from services.infrastructure.monitoring.ws_metrics import record_kitty_hydrate_cache_miss
from services.kitty.infra.bootstrap.kitty_native_spec import native_spec_to_pseudo_nodes
from services.kitty.infra.desktop.kitty_canvas_owner_presence import (
    has_kitty_canvas_owner_present,
)
from services.kitty.infra.desktop.kitty_desktop_focus import get_kitty_desktop_focus_diagram
from services.kitty.infra.redis.kitty_session_redis import (
    fetch_kitty_sessionmeta_for_user,
    load_kitty_live_context,
)
from services.kitty.infra.scope.kitty_ws_scope import normalize_kitty_diagram_session_id
from services.redis.cache.redis_diagram_cache import get_diagram_cache

logger = logging.getLogger(__name__)


def _migrate_identity_payload(payload: Dict[str, Any], diagram_type: str) -> None:
    """Migrate leftover slot ids on a live diagram payload."""
    if diagram_type in {"mindmap", "mind_map"}:
        migrate_mindmap_diagram_payload(payload)
        return
    if is_thinking_map_diagram_type(diagram_type):
        migrate_thinking_map_diagram_payload(payload, diagram_type)


async def _bootstrap_from_library_scope(
    user_id: int,
    scope: str,
    desktop_focus: Dict[str, Any],
) -> Dict[str, Any]:
    """Hydrate a library diagram as the mobile/watch recommended scope."""
    merged, dt, panel = await merge_voice_context_with_library(
        user_id,
        {"diagram_library_id": scope, "diagram_data": {}},
        diagram_type="circle_map",
        active_panel="none",
        prefer_server_diagram_nodes=True,
    )
    try:
        cached = await get_diagram_cache().get_diagram(user_id, scope)
    except (RuntimeError, ValueError, TypeError, OSError):
        cached = None
    has_row = cached is not None
    has_visible = diagram_data_has_visible_content(merged.get("diagram_data") or {})
    source: str = "library" if has_row or has_visible else "empty"
    return {
        "recommended_scope": scope if source != "empty" else None,
        "desktop_focus": desktop_focus,
        "context": merged,
        "diagram_type": dt,
        "active_panel": panel,
        "source": source,
    }


def _node_display_text(node: Dict[str, Any]) -> str:
    """Node display text."""
    text_raw = str(node.get("text") or "").strip()
    if text_raw:
        return text_raw
    data = node.get("data")
    if isinstance(data, dict):
        label = data.get("label")
        if isinstance(label, str) and label.strip():
            return label.strip()
        alt = data.get("text")
        if isinstance(alt, str):
            return alt.strip()
    return ""


def _live_node_position(node: Dict[str, Any]) -> Optional[Dict[str, float]]:
    """Keep canvas x/y so voice outline numbers match painted chrome."""
    position = node.get("position")
    if not isinstance(position, dict):
        return None
    x_val = position.get("x")
    y_val = position.get("y")
    if not isinstance(x_val, (int, float)) or not isinstance(y_val, (int, float)):
        return None
    return {"x": float(x_val), "y": float(y_val)}


_IDENTITY_DATA_KEYS = (
    "mindMapUid",
    "mindMapSide",
    "mindMapDepth",
    "mindMapLegacyId",
    "circleMapUid",
    "circleMapLegacyId",
    "bubbleMapUid",
    "bubbleMapLegacyId",
    "doubleBubbleMapUid",
    "doubleBubbleMapLegacyId",
    "doubleBubbleRole",
    "treeMapUid",
    "treeMapLegacyId",
    "categoryIndex",
    "leafIndex",
    "parentCategoryId",
    "nodeType",
    "braceMapUid",
    "braceMapLegacyId",
    "flowMapUid",
    "flowMapLegacyId",
    "stepIndex",
    "substepIndex",
    "parentStepId",
    "multiFlowMapUid",
    "multiFlowMapLegacyId",
    "multiFlowRole",
    "bridgeMapUid",
    "bridgeMapLegacyId",
    "groupIndex",
    "pairIndex",
    "position",
)


def _identity_data_for_live(node: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Keep identity + stamped location through library→live hydrate."""
    data = node.get("data")
    if not isinstance(data, dict):
        return None
    out: Dict[str, Any] = {}
    for key in _IDENTITY_DATA_KEYS:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            out[key] = value.strip()
        elif isinstance(value, int) and not isinstance(value, bool):
            out[key] = value
        elif key == "position" and value in ("left", "right"):
            out[key] = value
        elif key in {"doubleBubbleRole", "multiFlowRole", "nodeType"} and isinstance(value, str):
            out[key] = value
    return out or None


# Mind-map visuals survive loadFromSpec only via these top-level extras
# (tree rebuild discards wire node.style). Keep in sync with FE mindMapLiveSpecExtras.
_MINDMAP_LIVE_SPEC_EXTRA_KEYS = (
    "_node_styles",
    "_mindmap_theme",
    "_mindmap_diagram_style",
    "_mindmap_branch_numbering",
    "_mindmap_branch_numbering_prefix",
    "_mindmap_branch_numbering_nested",
    "_mindmap_canvas",
    "_collapsed_paths",
)


def _attach_mindmap_live_spec_extras(
    diagram_data: Dict[str, Any],
    spec: Dict[str, Any],
    diagram_type: str,
) -> None:
    """Copy durable mind-map extras from a library/DB spec into live diagram_data."""
    if diagram_type not in ("mindmap", "mind_map"):
        return
    for key in _MINDMAP_LIVE_SPEC_EXTRA_KEYS:
        value = spec.get(key)
        if value is not None:
            diagram_data[key] = value


def diagram_data_from_saved_spec(spec: Dict[str, Any], diagram_type: str) -> Dict[str, Any]:
    """
    Build VoiceContext-style diagram_data from stored spec (DB/cache shape).

    Prefer client-built payloads when present; this supplies a server-side baseline
    when hydrating from library rows.
    """
    nodes_raw = spec.get("nodes")
    if not isinstance(nodes_raw, list):
        nodes_raw = []
    children: List[Dict[str, Any]] = []
    vue_nodes: List[Dict[str, Any]] = []
    for index, n in enumerate(nodes_raw):
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or f"n{index}")
        text = _node_display_text(n)
        children.append({"id": nid, "index": len(children), "text": text})
        vue_node: Dict[str, Any] = {"id": nid, "text": text, "type": n.get("type")}
        uid_data = _identity_data_for_live(n)
        if uid_data is not None:
            vue_node["data"] = uid_data
        position = _live_node_position(n)
        if position is not None:
            vue_node["position"] = position
        vue_nodes.append(vue_node)

    diagram_data: Dict[str, Any] = {
        "diagram_type": diagram_type,
        "children": children,
        "selected_nodes": [],
    }
    if vue_nodes:
        diagram_data["nodes"] = vue_nodes
    if isinstance(spec.get("connections"), list):
        diagram_data["connections"] = spec["connections"]
    if isinstance(spec.get("focus_question"), str) and spec["focus_question"].strip():
        diagram_data["focus_question"] = spec["focus_question"]
    if diagram_type == "concept_map":
        diagram_data["relationships"] = relationships_from_concept_map_spec(spec)
    topic = spec.get("topic")
    if isinstance(topic, dict):
        ttext = _node_display_text(topic)
        if ttext:
            diagram_data["center"] = {"text": ttext}
    elif isinstance(spec.get("center"), dict):
        diagram_data["center"] = spec["center"]
    _attach_mindmap_live_spec_extras(diagram_data, spec, diagram_type)
    _migrate_identity_payload(diagram_data, diagram_type)
    return diagram_data


def diagram_data_from_library_row(cached: Dict[str, Any]) -> Dict[str, Any]:
    """Hydrate ``diagram_data`` from a RedisDiagramCache/DB row (any spec shape)."""
    row_type = str(cached.get("diagram_type") or "circle_map")
    spec = cached.get("spec")
    if not isinstance(spec, dict):
        spec = {}
    pseudo = native_spec_to_pseudo_nodes(spec, row_type)
    if pseudo is None:
        return diagram_data_from_saved_spec(spec, row_type)
    merged_spec = {**spec, "nodes": pseudo}
    return diagram_data_from_saved_spec(merged_spec, row_type)


async def merge_voice_context_with_library(
    user_id: int,
    client_context: Dict[str, Any],
    *,
    diagram_type: str,
    active_panel: str,
    prefer_server_diagram_nodes: bool = False,
) -> Tuple[Dict[str, Any], str, str]:
    """
    Hydrate from RedisDiagramCache/DB when diagram_library_id is set.

    Policy:
    - Server row (when found) supplies title, diagram_type, and baseline diagram_data
      from saved spec.
    - Client wins for selected_nodes (ephemeral).
    - Client diagram_data with non-empty children wins over server baseline for
      node payloads; otherwise server baseline is used.
    - When ``prefer_server_diagram_nodes`` is True and a library row exists, server
      ``children``, ``nodes``, and ``connections`` stay authoritative so desktop-only edits
      remain visible to Kitty without relying on the phone resending canvas state.

    Returns (merged_context, resolved_diagram_type, resolved_active_panel).
    """
    merged = copy.deepcopy(client_context) if client_context else {}
    raw_lib = merged.get("diagram_library_id")
    if raw_lib is not None and not isinstance(raw_lib, str):
        merged["diagram_library_id"] = str(raw_lib).strip()
    library_id = merged.get("diagram_library_id")
    if not library_id or not isinstance(library_id, str) or not library_id.strip():
        merged.setdefault("diagram_data", merged.get("diagram_data") or {})
        return merged, diagram_type, active_panel

    cached: Optional[Dict[str, Any]] = None
    try:
        cached = await get_diagram_cache().get_diagram(user_id, library_id)
    except (RuntimeError, ValueError, TypeError, OSError) as exc:
        logger.warning("[KittyHydrate] cache/diagram load failed id=%s: %s", library_id, exc)

    if not cached:
        record_kitty_hydrate_cache_miss()
        merged.setdefault("diagram_data", merged.get("diagram_data") or {})
        return merged, diagram_type, active_panel

    row_title = str(cached.get("title") or "").strip()
    row_type = str(cached.get("diagram_type") or diagram_type or "circle_map")

    server_dd = diagram_data_from_library_row(cached)
    client_dd = merged.get("diagram_data")
    if not isinstance(client_dd, dict):
        client_dd = {}

    merged_dd: Dict[str, Any] = {**server_dd}
    skip_keys = {"children"}
    if prefer_server_diagram_nodes:
        skip_keys = {"children", "nodes", "connections"}
    for key, val in client_dd.items():
        if key in skip_keys:
            continue
        merged_dd[key] = val
    if not prefer_server_diagram_nodes:
        client_children = client_dd.get("children")
        if isinstance(client_children, list) and len(client_children) > 0:
            merged_dd["children"] = client_children
    merged["diagram_data"] = merged_dd

    sel = merged.get("selected_nodes")
    if not isinstance(sel, list) and isinstance(client_dd.get("selected_nodes"), list):
        sel = client_dd["selected_nodes"]
    if isinstance(sel, list):
        merged["selected_nodes"] = sel
        merged["diagram_data"]["selected_nodes"] = sel

    if row_title and not str(merged.get("diagram_display_title") or "").strip():
        merged["diagram_display_title"] = row_title

    resolved_type = row_type or diagram_type
    merged["diagram_type"] = resolved_type

    return merged, resolved_type, active_panel


def diagram_data_has_visible_content(diagram_data: Dict[str, Any]) -> bool:
    """True if diagram_data carries at least topic or nodes for Kitty instructions."""
    children = diagram_data.get("children")
    if isinstance(children, list) and len(children) > 0:
        return True
    nodes = diagram_data.get("nodes")
    if isinstance(nodes, list) and len(nodes) > 0:
        return True
    center = diagram_data.get("center")
    if isinstance(center, dict) and str(center.get("text") or "").strip():
        return True
    return False


async def try_build_context_from_live_spec(
    scope: str,
    user_id: int,
) -> Optional[Tuple[Dict[str, Any], str, str]]:
    """
    Build VoiceContext from Redis live_spec when a non-mobile desktop Kitty session owns scope.

    Returns (merged_context, diagram_type, active_panel) or None.
    """
    meta = await fetch_kitty_sessionmeta_for_user(scope, user_id)
    if not meta:
        return None
    if meta.get("client_lane") == "mobile":
        return None
    live = await load_kitty_live_context(scope)
    if not live:
        return None
    raw_dd = live.get("diagram_data")
    if not isinstance(raw_dd, dict):
        return None
    diagram_data = copy.deepcopy(raw_dd)
    if not diagram_data_has_visible_content(diagram_data):
        return None

    diagram_type = str(live.get("diagram_type") or diagram_data.get("diagram_type") or "circle_map")
    _migrate_identity_payload(diagram_data, diagram_type)
    active_panel = str(live.get("active_panel") or "none")
    lib_raw = live.get("diagram_library_id")
    library_id = lib_raw if isinstance(lib_raw, str) and lib_raw.strip() else scope

    title_raw = live.get("diagram_display_title")
    diagram_display_title = title_raw if isinstance(title_raw, str) else ""

    selected: List[Any] = []
    sn = live.get("selected_nodes")
    if isinstance(sn, list):
        selected = sn

    merged: Dict[str, Any] = {
        "diagram_data": diagram_data,
        "diagram_type": diagram_type,
        "selected_nodes": selected,
        "diagram_library_id": normalize_kitty_diagram_session_id(library_id) or library_id,
    }
    if diagram_display_title.strip():
        merged["diagram_display_title"] = diagram_display_title.strip()

    diagram_data.setdefault("diagram_type", diagram_type)
    diagram_data["selected_nodes"] = selected

    return merged, diagram_type, active_panel


async def resolve_mobile_open_bootstrap(
    user_id: int,
    *,
    client_suggested_scope: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Mobile Kitty preflight: desktop Redis live_spec (non-mobile) then library merge.

    Pairing uses two events, not a freshness clock: ``desktop_focus`` is which
    library the canvas last published; ``canvas_owner_present`` is whether that
    canvas-owner WebSocket is still live. Clients must honor ``recommended_scope``
    and must not bind from leftover ``desktop_focus.diagram_library_id`` alone.

    Returns keys: recommended_scope, desktop_focus, context, diagram_type, active_panel,
    source (live | library | empty).
    """
    focus_lib_id, focus_ts = await get_kitty_desktop_focus_diagram(user_id)
    focus_norm = normalize_kitty_diagram_session_id(focus_lib_id) if focus_lib_id else None
    client_norm = normalize_kitty_diagram_session_id(client_suggested_scope) if client_suggested_scope else None

    owner_present = False
    if focus_norm:
        owner_present = await has_kitty_canvas_owner_present(user_id, focus_norm)
    desktop_focus: Dict[str, Any] = {
        "diagram_library_id": focus_norm,
        "updated_at": focus_ts,
        "canvas_owner_present": owner_present,
    }

    candidates: List[Tuple[str, int, int]] = []
    seen_scopes: set[str] = set()
    for scope in (client_norm, focus_norm):
        if not scope or scope in seen_scopes:
            continue
        seen_scopes.add(scope)
        meta = await fetch_kitty_sessionmeta_for_user(scope, user_id)
        meta_ts_raw = meta.get("updated_at") if isinstance(meta, dict) else None
        meta_ts = int(meta_ts_raw) if isinstance(meta_ts_raw, int) else -1
        focus_score = int(focus_ts) if (scope == focus_norm and isinstance(focus_ts, int)) else -1
        freshness = max(meta_ts, focus_score)
        focus_rank = 1 if scope == focus_norm else 0
        candidates.append((scope, freshness, focus_rank))

    candidates.sort(key=lambda item: (item[1], item[2]), reverse=True)
    for scope, _freshness, _focus_rank in candidates:
        live_out = await try_build_context_from_live_spec(scope, user_id)
        if live_out:
            merged_ctx, dt, panel = live_out
            return {
                "recommended_scope": scope,
                "desktop_focus": desktop_focus,
                "context": merged_ctx,
                "diagram_type": dt,
                "active_panel": panel,
                "source": "live",
            }

    # Library hydrate: explicit mobile suggestion, or a live desktop canvas
    # (canvas-owner WS lease). Crash leftovers without an owner stay unbound.
    if client_norm:
        return await _bootstrap_from_library_scope(user_id, client_norm, desktop_focus)
    if focus_norm and owner_present:
        return await _bootstrap_from_library_scope(user_id, focus_norm, desktop_focus)

    return {
        "recommended_scope": None,
        "desktop_focus": desktop_focus,
        "context": {
            "diagram_data": {},
            "selected_nodes": [],
            "diagram_type": "circle_map",
        },
        "diagram_type": "circle_map",
        "active_panel": "none",
        "source": "empty",
    }
