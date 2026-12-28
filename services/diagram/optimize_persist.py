"""
Write a guarded optimize tree back onto the canvas persist spec.

Keeps node ids, styles, and presentation extras. Only text and parent links change.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Dict, List, Set

from services.diagram.semantic_spec_validation import is_canvas_persist_spec

_SKIP_NODE_TYPES = frozenset({"boundary", "label", "summary"})
_PERSIST_TREE_TYPES = frozenset({"mind_map", "tree_map"})


def can_project_optimize_tree(spec: Dict[str, Any], diagram_type: str) -> bool:
    """True when the canvas spec can keep its node ids after optimize."""
    return diagram_type in _PERSIST_TREE_TYPES and is_canvas_persist_spec(spec)


def _node_by_id(spec: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    nodes = spec.get("nodes")
    found: Dict[str, Dict[str, Any]] = {}
    if not isinstance(nodes, list):
        return found
    for node in nodes:
        if isinstance(node, dict) and node.get("id"):
            found[str(node["id"])] = node
    return found


def _write_text(node: Dict[str, Any], text: str) -> Dict[str, Any]:
    updated = dict(node)
    updated["text"] = text
    if "label" in updated:
        updated["label"] = text
    data = updated.get("data")
    if isinstance(data, dict) and ("label" in data or "text" in data):
        next_data = dict(data)
        if "label" in next_data:
            next_data["label"] = text
        if "text" in next_data:
            next_data["text"] = text
        updated["data"] = next_data
    return updated


def _kept_id(source_ids: Any, originals: Dict[str, Dict[str, Any]]) -> str:
    if not isinstance(source_ids, list):
        return ""
    for item in source_ids:
        node_id = str(item).strip()
        if node_id in originals:
            return node_id
    return ""


def _place_tree(
    children: Any,
    parent_id: str,
    originals: Dict[str, Dict[str, Any]],
    placed: Dict[str, Dict[str, Any]],
    links: List[tuple[str, str]],
) -> None:
    if not isinstance(children, list):
        return
    for child in children:
        if not isinstance(child, dict):
            continue
        node_id = _kept_id(child.get("source_ids"), originals)
        if not node_id or node_id in placed:
            continue
        text = str(child.get("text") or "").strip()
        if text:
            placed[node_id] = _write_text(originals[node_id], text)
        else:
            placed[node_id] = dict(originals[node_id])
        if parent_id:
            links.append((parent_id, node_id))
        _place_tree(child.get("children"), node_id, originals, placed, links)


def _connection(source: str, target: str, previous: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    existing = previous.get(f"{source}->{target}")
    if existing is not None:
        return dict(existing)
    return {"id": f"{source}-{target}", "source": source, "target": target}


def project_tree_onto_persist(
    original_spec: Dict[str, Any],
    guarded: Dict[str, Any],
) -> Dict[str, Any]:
    """Rebuild nodes and connections from the guarded source-id tree."""
    originals = _node_by_id(original_spec)
    placed: Dict[str, Dict[str, Any]] = {}
    links: List[tuple[str, str]] = []
    topic = str(guarded.get("topic") or "").strip()
    if "topic" in originals and topic:
        placed["topic"] = _write_text(originals["topic"], topic)
    elif "topic" in originals:
        placed["topic"] = dict(originals["topic"])
    _place_tree(guarded.get("children"), "topic" if "topic" in placed else "", originals, placed, links)

    kept_ids: Set[str] = set(placed)
    for node_id, node in originals.items():
        if node_id in placed:
            continue
        if str(node.get("type") or "") in _SKIP_NODE_TYPES:
            placed[node_id] = dict(node)
            kept_ids.add(node_id)

    previous: Dict[str, Dict[str, Any]] = {}
    raw_connections = original_spec.get("connections")
    if isinstance(raw_connections, list):
        for connection in raw_connections:
            if not isinstance(connection, dict):
                continue
            source = str(connection.get("source") or "")
            target = str(connection.get("target") or "")
            if source and target:
                previous[f"{source}->{target}"] = connection

    tree_links = {f"{source}->{target}" for source, target in links}
    connections: List[Dict[str, Any]] = [_connection(source, target, previous) for source, target in links]
    if isinstance(raw_connections, list):
        for connection in raw_connections:
            if not isinstance(connection, dict):
                continue
            source = str(connection.get("source") or "")
            target = str(connection.get("target") or "")
            pair = f"{source}->{target}"
            if source not in kept_ids or target not in kept_ids or pair in tree_links:
                continue
            source_type = str(originals.get(source, {}).get("type") or "")
            target_type = str(originals.get(target, {}).get("type") or "")
            if source_type in _SKIP_NODE_TYPES or target_type in _SKIP_NODE_TYPES:
                connections.append(dict(connection))

    updated = dict(original_spec)
    order = [node_id for node_id in originals if node_id in placed]
    updated["nodes"] = [placed[node_id] for node_id in order]
    updated["connections"] = connections
    styles = updated.get("_node_styles")
    if isinstance(styles, dict):
        updated["_node_styles"] = {key: value for key, value in styles.items() if str(key) in kept_ids}
    return updated


def _collect_rewrite_texts(node: Dict[str, Any], into: Dict[str, str]) -> None:
    source_ids = node.get("source_ids") or node.get("topic_source_ids")
    text = str(node.get("text") or node.get("topic") or "").strip()
    if isinstance(source_ids, list) and text:
        for source_id in source_ids:
            key = str(source_id).strip()
            if key and key not in into:
                into[key] = text
    children = node.get("children")
    if isinstance(children, list):
        for child in children:
            if isinstance(child, dict):
                _collect_rewrite_texts(child, into)


def rewrite_concept_map_persist_texts(
    original_spec: Dict[str, Any],
    optimized: Dict[str, Any],
) -> Dict[str, Any]:
    """Rewrite Novak persist node labels and keep the bipartite connections."""
    texts: Dict[str, str] = {}
    _collect_rewrite_texts(optimized, texts)
    topic = str(optimized.get("topic") or "").strip()
    nodes = original_spec.get("nodes")
    updated_nodes: List[Dict[str, Any]] = []
    if isinstance(nodes, list):
        for node in nodes:
            if not isinstance(node, dict):
                continue
            node_id = str(node.get("id") or "")
            rewritten = texts.get(node_id)
            updated_nodes.append(_write_text(node, rewritten) if rewritten else dict(node))
    if topic:
        rewritten_nodes: List[Dict[str, Any]] = []
        for node in updated_nodes:
            node_id = str(node.get("id") or "")
            data = node.get("data")
            is_focus = node_id == "focus-question" or (
                isinstance(data, dict) and data.get("novakRole") == "focus_question"
            )
            rewritten_nodes.append(_write_text(node, topic) if is_focus else node)
        updated_nodes = rewritten_nodes
    updated = dict(original_spec)
    updated["nodes"] = updated_nodes
    if topic:
        updated["topic"] = topic
        if "focus_question" in updated:
            updated["focus_question"] = topic
    updated["type"] = "concept_map"
    return updated
