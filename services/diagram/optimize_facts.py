"""
Extract theme, frame, and labels from a live diagram spec for one-click optimize.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import unicodedata
from typing import Any, Dict, List, Sequence, Set

from services.diagram.semantic_spec_validation import (
    is_canvas_persist_spec,
    normalize_diagram_type_slug,
)

_THEME_KEYS = ("topic", "title", "whole", "event", "left", "right", "central_topic")
_LABEL_KEYS = ("text", "label", "topic", "title", "name", "whole", "event")
_SKIP_NODE_TYPES = frozenset({"boundary", "label", "summary"})
_MAX_LABELS = 400


def strip_label(value: Any) -> str:
    """Keep the original glyphs; only drop surrounding space."""
    if value is None:
        return ""
    return str(value).strip()


def normalize_label(value: Any) -> str:
    """NFKC + strip so constraint checks ignore width and surrounding space."""
    if value is None:
        return ""
    return unicodedata.normalize("NFKC", strip_label(value)).strip()


def _clean(value: Any) -> str:
    return strip_label(value)


def _node_label(node: Dict[str, Any]) -> str:
    for key in _LABEL_KEYS:
        cleaned = _clean(node.get(key))
        if cleaned:
            return cleaned
    data = node.get("data")
    if isinstance(data, dict):
        for key in _LABEL_KEYS:
            cleaned = _clean(data.get(key))
            if cleaned:
                return cleaned
    return ""


def _walk_native_labels(value: Any, sink: List[str], *, depth: int = 0) -> None:
    if depth > 16 or len(sink) >= _MAX_LABELS:
        return
    if isinstance(value, dict):
        for key in _LABEL_KEYS:
            cleaned = _clean(value.get(key))
            if cleaned:
                sink.append(cleaned)
                break
        for child_key in (
            "children",
            "parts",
            "subparts",
            "substeps",
            "analogies",
            "relationships",
            "attributes",
            "context",
            "steps",
            "causes",
            "effects",
            "concepts",
            "similarities",
            "left_differences",
            "right_differences",
        ):
            child = value.get(child_key)
            if isinstance(child, list):
                for item in child:
                    if isinstance(item, str):
                        cleaned = _clean(item)
                        if cleaned:
                            sink.append(cleaned)
                    else:
                        _walk_native_labels(item, sink, depth=depth + 1)
        return
    if isinstance(value, list):
        for item in value:
            _walk_native_labels(item, sink, depth=depth + 1)


def collect_spec_labels(spec: Dict[str, Any]) -> List[str]:
    """Collect unique labels from a persist or native spec, first-seen order."""
    found: List[str] = []
    seen: Set[str] = set()
    nodes = spec.get("nodes")
    if isinstance(nodes, list) and nodes:
        for node in nodes:
            if not isinstance(node, dict):
                continue
            node_type = str(node.get("type") or "")
            if node_type in _SKIP_NODE_TYPES:
                continue
            label = _node_label(node)
            key = normalize_label(label)
            if not key or key in seen:
                continue
            seen.add(key)
            found.append(label)
            if len(found) >= _MAX_LABELS:
                return found
    native: List[str] = []
    _walk_native_labels(spec, native)
    for label in native:
        key = normalize_label(label)
        if not key or key in seen:
            continue
        seen.add(key)
        found.append(label)
        if len(found) >= _MAX_LABELS:
            break
    return found


def extract_theme_fields(spec: Dict[str, Any], diagram_type: str) -> Dict[str, str]:
    """Read the original topic / title / pair fields from either spec shape."""
    theme: Dict[str, str] = {}
    for key in _THEME_KEYS:
        cleaned = _clean(spec.get(key))
        if cleaned:
            theme[key] = cleaned
    nodes = spec.get("nodes")
    if isinstance(nodes, list):
        for node in nodes:
            if not isinstance(node, dict):
                continue
            node_id = str(node.get("id") or "")
            node_type = str(node.get("type") or "")
            label = _node_label(node)
            if not label:
                continue
            is_root = node_id in ("topic", "flow-topic") or node_type in (
                "topic",
                "center",
                "whole",
                "event",
            )
            if is_root:
                theme.setdefault("topic", label)
                if node_type == "whole" or diagram_type == "brace_map":
                    theme.setdefault("whole", label)
                if node_type == "event" or diagram_type == "multi_flow_map":
                    theme.setdefault("event", label)
                if diagram_type == "flow_map":
                    theme.setdefault("title", label)
            if node_id == "left-topic" or node_type == "left":
                theme.setdefault("left", label)
            if node_id == "right-topic" or node_type == "right":
                theme.setdefault("right", label)
    if diagram_type == "brace_map" and "whole" not in theme and "topic" in theme:
        theme["whole"] = theme["topic"]
    if diagram_type == "flow_map" and "title" not in theme and "topic" in theme:
        theme["title"] = theme["topic"]
    if diagram_type == "multi_flow_map" and "event" not in theme and "topic" in theme:
        theme["event"] = theme["topic"]
    return theme


def _connection_ends(connection: Dict[str, Any]) -> tuple[str, str]:
    source = str(connection.get("source") or connection.get("from") or "")
    target = str(connection.get("target") or connection.get("to") or "")
    return source, target


def _first_level_from_nodes(spec: Dict[str, Any], diagram_type: str) -> List[str]:
    nodes = spec.get("nodes")
    if not isinstance(nodes, list):
        return []
    by_id: Dict[str, Dict[str, Any]] = {}
    for node in nodes:
        if isinstance(node, dict) and node.get("id"):
            by_id[str(node["id"])] = node
    raw_connections = spec.get("connections")
    if isinstance(raw_connections, list):
        connections = raw_connections
    else:
        raw_edges = spec.get("edges")
        connections = raw_edges if isinstance(raw_edges, list) else []
    roots = {"topic", "flow-topic", "left-topic", "right-topic"}
    labels: List[str] = []
    seen: Set[str] = set()
    if diagram_type in ("mind_map", "mindmap", "tree_map", "brace_map", "flow_map"):
        for connection in connections:
            if not isinstance(connection, dict):
                continue
            source, target = _connection_ends(connection)
            if source not in roots:
                continue
            child = by_id.get(target)
            if child is None:
                continue
            label = _node_label(child)
            key = normalize_label(label)
            if not key or key in seen:
                continue
            seen.add(key)
            labels.append(label)
        if labels:
            return labels
    role_types = {
        "bubble_map": {"bubble"},
        "circle_map": {"child", "bubble"},
        "double_bubble_map": {"bubble", "child"},
        "multi_flow_map": {"child"},
        "bridge_map": {"child"},
        "concept_map": {"child", "bubble"},
    }
    wanted = role_types.get(diagram_type, set())
    for node in nodes:
        if not isinstance(node, dict):
            continue
        node_type = str(node.get("type") or "")
        if wanted and node_type not in wanted:
            continue
        if not wanted and node_type in ("topic", "center", "boundary", "label"):
            continue
        label = _node_label(node)
        key = normalize_label(label)
        if not key or key in seen:
            continue
        seen.add(key)
        labels.append(label)
    return labels


def _string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    labels: List[str] = []
    for item in value:
        if isinstance(item, str):
            cleaned = _clean(item)
            if cleaned:
                labels.append(cleaned)
        elif isinstance(item, dict):
            cleaned = _clean(item.get("text") or item.get("label") or item.get("name"))
            if cleaned:
                labels.append(cleaned)
    return labels


def extract_framework_labels(spec: Dict[str, Any], diagram_type: str) -> List[str]:
    """First-level frame: branches, attributes, steps, causes, or concepts."""
    slug = normalize_diagram_type_slug(diagram_type)
    if slug in ("mind_map", "tree_map"):
        native = _string_list(spec.get("children"))
        if native:
            return native
    if slug == "bubble_map":
        native = _string_list(spec.get("attributes"))
        if native:
            return native
    if slug == "circle_map":
        native = _string_list(spec.get("context") or spec.get("contexts"))
        if native:
            return native
    if slug == "brace_map":
        native = _string_list(spec.get("parts"))
        if native:
            return native
    if slug == "flow_map":
        native = _string_list(spec.get("steps"))
        if native:
            return native
    if slug == "multi_flow_map":
        causes = _string_list(spec.get("causes"))
        effects = _string_list(spec.get("effects"))
        if causes or effects:
            return causes + effects
    if slug == "concept_map":
        native = _string_list(spec.get("concepts"))
        if native:
            return native
        nodes = spec.get("nodes")
        if isinstance(nodes, list):
            labels: List[str] = []
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                node_type = str(node.get("type") or "")
                data = node.get("data")
                role = data.get("novakRole") if isinstance(data, dict) else None
                if node_type in ("topic", "linking_phrase") or role in (
                    "focus_question",
                    "linking_phrase",
                ):
                    continue
                label = _node_label(node)
                if label:
                    labels.append(label)
            if labels:
                return labels
    if slug == "double_bubble_map":
        labels = []
        for key in ("left", "right"):
            cleaned = _clean(spec.get(key) or spec.get(f"{key}_topic"))
            if cleaned:
                labels.append(cleaned)
        if labels:
            return labels
    if slug == "bridge_map":
        analogies = spec.get("analogies")
        if isinstance(analogies, list) and analogies:
            labels = []
            for item in analogies:
                if not isinstance(item, dict):
                    continue
                left = _clean(item.get("left"))
                right = _clean(item.get("right"))
                if left:
                    labels.append(left)
                if right:
                    labels.append(right)
            if labels:
                return labels
    if is_canvas_persist_spec(spec):
        return _first_level_from_nodes(spec, slug)
    return []


def allowed_label_keys(labels: Sequence[str]) -> Set[str]:
    """Normalized original labels used by structure-only filtering."""
    return {normalize_label(label) for label in labels if normalize_label(label)}
