"""
Build the id-bearing source tree that one-click optimize treats as the only fact source.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from services.diagram.optimize_facts import strip_label
from services.diagram.semantic_spec_validation import (
    is_canvas_persist_spec,
    normalize_diagram_type_slug,
)

_SKIP_NODE_TYPES = frozenset({"boundary", "label", "summary"})
_ROOT_IDS = frozenset({"topic", "focus-question", "flow-topic", "left-topic", "right-topic"})


def _node_text(node: Dict[str, Any]) -> str:
    for key in ("text", "label", "name", "topic", "title"):
        cleaned = strip_label(node.get(key))
        if cleaned:
            return cleaned
    data = node.get("data")
    if isinstance(data, dict):
        for key in ("text", "label", "name", "topic", "title"):
            cleaned = strip_label(data.get(key))
            if cleaned:
                return cleaned
    return ""


def _child_ids(spec: Dict[str, Any]) -> Dict[str, List[str]]:
    raw = spec.get("connections")
    if not isinstance(raw, list):
        raw = spec.get("edges")
    children: Dict[str, List[str]] = {}
    if not isinstance(raw, list):
        return children
    for connection in raw:
        if not isinstance(connection, dict):
            continue
        source = str(connection.get("source") or connection.get("from") or "")
        target = str(connection.get("target") or connection.get("to") or "")
        if source and target:
            children.setdefault(source, []).append(target)
    return children


def _persist_tree(spec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    nodes = spec.get("nodes")
    if not isinstance(nodes, list):
        return None
    by_id: Dict[str, Dict[str, Any]] = {}
    for node in nodes:
        if not isinstance(node, dict) or not node.get("id"):
            continue
        if str(node.get("type") or "") in _SKIP_NODE_TYPES:
            continue
        by_id[str(node["id"])] = node
    if not by_id:
        return None
    root_id = next((node_id for node_id in _ROOT_IDS if node_id in by_id), "")
    if not root_id:
        root_id = next(iter(by_id))
    children = _child_ids(spec)

    def walk(node_id: str, seen: set[str]) -> Dict[str, Any]:
        node = by_id[node_id]
        nested: List[Dict[str, Any]] = []
        if node_id not in seen:
            seen.add(node_id)
            for child_id in children.get(node_id, []):
                if child_id in by_id:
                    nested.append(walk(child_id, seen))
        return {"id": node_id, "text": _node_text(node), "children": nested}

    seen: set[str] = set()
    tree = walk(root_id, seen)
    leftovers: List[Dict[str, Any]] = []
    for node_id in by_id:
        if node_id in seen:
            continue
        leftovers.append(walk(node_id, seen))
    if leftovers:
        nested = tree.get("children")
        children_list = nested if isinstance(nested, list) else []
        tree["children"] = children_list + leftovers
    return tree


def _list_nodes(items: Any, prefix: str) -> List[Dict[str, Any]]:
    if not isinstance(items, list):
        return []
    built: List[Dict[str, Any]] = []
    for index, item in enumerate(items):
        node_id = f"{prefix}{index}"
        nested: List[Dict[str, Any]] = []
        if isinstance(item, str):
            text = strip_label(item)
        elif isinstance(item, dict):
            text = _node_text(item)
            raw_id = strip_label(item.get("id"))
            if raw_id:
                node_id = raw_id
            nested = _list_nodes(
                item.get("subparts") or item.get("children") or item.get("substeps"),
                f"{node_id}.",
            )
        else:
            continue
        if text:
            built.append({"id": node_id, "text": text, "children": nested})
    return built


def _native_list_children(spec: Dict[str, Any], slug: str) -> List[Dict[str, Any]]:
    """Flat native fields that are not a mind-map children tree."""
    if slug == "bubble_map":
        return _list_nodes(spec.get("attributes"), "a")
    if slug == "circle_map":
        return _list_nodes(spec.get("context") or spec.get("contexts"), "a")
    if slug == "brace_map":
        return _list_nodes(spec.get("parts"), "p")
    if slug == "flow_map":
        return _list_nodes(spec.get("steps"), "s")
    if slug == "multi_flow_map":
        return _list_nodes(spec.get("causes"), "c") + _list_nodes(spec.get("effects"), "e")
    if slug == "concept_map":
        return _list_nodes(spec.get("concepts"), "c")
    if slug == "double_bubble_map":
        return (
            _list_nodes(spec.get("similarities"), "s")
            + _list_nodes(spec.get("left_differences"), "l")
            + _list_nodes(spec.get("right_differences"), "r")
        )
    if slug == "bridge_map":
        pairs = spec.get("analogies")
        built: List[Dict[str, Any]] = []
        if isinstance(pairs, list):
            for index, item in enumerate(pairs):
                if not isinstance(item, dict):
                    continue
                left = strip_label(item.get("left"))
                right = strip_label(item.get("right"))
                if left:
                    built.append({"id": f"bl{index}", "text": left, "children": []})
                if right:
                    built.append({"id": f"br{index}", "text": right, "children": []})
        return built
    return []


def _native_mind_tree(spec: Dict[str, Any]) -> Dict[str, Any]:
    topic = strip_label(spec.get("topic") or spec.get("title") or spec.get("whole"))

    def walk(children: Any, prefix: str) -> List[Dict[str, Any]]:
        if not isinstance(children, list):
            return []
        built: List[Dict[str, Any]] = []
        for index, child in enumerate(children):
            node_id = f"{prefix}{index}"
            if isinstance(child, str):
                text = strip_label(child)
                nested: List[Dict[str, Any]] = []
            elif isinstance(child, dict):
                text = _node_text(child)
                raw_id = strip_label(child.get("id"))
                if raw_id:
                    node_id = raw_id
                nested = walk(child.get("children"), f"{node_id}.")
            else:
                continue
            if text:
                built.append({"id": node_id, "text": text, "children": nested})
        return built

    return {"id": "topic", "text": topic, "children": walk(spec.get("children"), "c")}


def build_optimize_source_tree(spec: Dict[str, Any], diagram_type: str) -> Dict[str, Any]:
    """Return ``{id, text, children}`` with a stable id on every original node."""
    slug = normalize_diagram_type_slug(diagram_type)
    if is_canvas_persist_spec(spec):
        tree = _persist_tree(spec)
        if tree is not None:
            return tree
    if slug in ("mind_map", "tree_map"):
        return _native_mind_tree(spec)
    topic = strip_label(
        spec.get("topic") or spec.get("title") or spec.get("whole") or spec.get("event") or spec.get("left")
    )
    return {"id": "topic", "text": topic, "children": _native_list_children(spec, slug)}


def alias_source_tree(tree: Dict[str, Any]) -> tuple[Dict[str, Any], Dict[str, str]]:
    """Rewrite node ids to short aliases so the model output stays within token limits."""
    aliases: Dict[str, str] = {}
    counter = 0

    def walk(node: Dict[str, Any]) -> Dict[str, Any]:
        nonlocal counter
        real_id = str(node.get("id") or "")
        if real_id == "topic":
            alias = "topic"
        else:
            alias = f"n{counter}"
            counter += 1
        aliases[alias] = real_id
        children = node.get("children")
        nested = []
        if isinstance(children, list):
            nested = [walk(child) for child in children if isinstance(child, dict)]
        return {"id": alias, "text": node.get("text") or "", "children": nested}

    return walk(tree), aliases


def index_source_tree(tree: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Map source id to ``{id, text, parent_id, depth}``."""
    indexed: Dict[str, Dict[str, Any]] = {}

    def walk(node: Dict[str, Any], parent_id: str, depth: int) -> None:
        node_id = str(node.get("id") or "")
        if not node_id or node_id in indexed:
            return
        indexed[node_id] = {
            "id": node_id,
            "text": strip_label(node.get("text")),
            "parent_id": parent_id,
            "depth": depth,
        }
        children = node.get("children")
        if isinstance(children, list):
            for child in children:
                if isinstance(child, dict):
                    walk(child, node_id, depth + 1)

    walk(tree, "", 0)
    return indexed
