"""
Enforce source-id constraints on a model optimize result.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

from models.requests.requests_diagram_optimize import OptimizeDiagramConstraints
from services.diagram.optimize_facts import strip_label
from services.diagram.optimize_source import (
    alias_source_tree,
    build_optimize_source_tree,
    index_source_tree,
)
from services.diagram.semantic_spec_validation import normalize_diagram_type_slug


def extract_optimized_map(parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Read optimized_map from the model envelope, or accept a bare diagram spec."""
    optimized = parsed.get("optimized_map")
    if isinstance(optimized, dict):
        return optimized
    return parsed


def _resolve_source_id(source_id: str, indexed: Dict[str, Dict[str, Any]], aliases: Dict[str, str]) -> str:
    if source_id in indexed:
        return source_id
    return aliases.get(source_id, source_id)


def _source_ids(
    node: Dict[str, Any],
    *,
    root: bool,
    indexed: Dict[str, Dict[str, Any]],
    aliases: Dict[str, str],
) -> List[str]:
    raw = node.get("topic_source_ids") if root else node.get("source_ids")
    if raw is None and root:
        raw = node.get("source_ids")
    if isinstance(raw, str) and raw.strip():
        raw_ids = [raw.strip()]
    elif isinstance(raw, list):
        raw_ids = [str(item).strip() for item in raw if str(item).strip()]
    else:
        raw_ids = []
    ids: List[str] = []
    for item in raw_ids:
        resolved = _resolve_source_id(item, indexed, aliases)
        if resolved and resolved not in ids:
            ids.append(resolved)
    return ids


def _child_text(node: Dict[str, Any]) -> str:
    return strip_label(node.get("text") or node.get("label") or node.get("name"))


def _guard_mind_children(
    children: Any,
    *,
    parent_id: str,
    indexed: Dict[str, Dict[str, Any]],
    aliases: Dict[str, str],
    policy: str,
    lock_nodes: bool,
    max_chars: int,
    seen: set[str],
) -> List[Dict[str, Any]]:
    if not isinstance(children, list):
        return []
    kept: List[Dict[str, Any]] = []
    for child in children:
        if not isinstance(child, dict):
            continue
        source_ids = _source_ids(child, root=False, indexed=indexed, aliases=aliases)
        if not source_ids or any(source_id not in indexed for source_id in source_ids):
            continue
        if policy == "structure" or lock_nodes:
            if len(source_ids) != 1:
                continue
            source_id = source_ids[0]
            if source_id in seen:
                continue
            if policy == "structure" and indexed[source_id]["parent_id"] != parent_id:
                continue
            text = indexed[source_id]["text"] if policy == "structure" else _child_text(child)
        else:
            if any(source_id in seen for source_id in source_ids):
                continue
            text = _child_text(child)
        if not text:
            continue
        if len(text) > max_chars:
            text = text[:max_chars]
        seen.update(source_ids)
        next_parent = source_ids[0]
        kept.append(
            {
                "text": text,
                "source_ids": source_ids,
                "children": _guard_mind_children(
                    child.get("children"),
                    parent_id=next_parent if policy == "structure" else parent_id,
                    indexed=indexed,
                    aliases=aliases,
                    policy=policy,
                    lock_nodes=lock_nodes,
                    max_chars=max_chars,
                    seen=seen,
                ),
            }
        )
    return kept


def _restore_missing_structure_nodes(
    children: List[Dict[str, Any]],
    *,
    parent_id: str,
    indexed: Dict[str, Dict[str, Any]],
    seen: set[str],
) -> List[Dict[str, Any]]:
    """Put back original same-parent nodes the constrained pass dropped."""
    restored: List[Dict[str, Any]] = []
    for child in children:
        node = dict(child)
        source_ids = node.get("source_ids")
        node_id = source_ids[0] if isinstance(source_ids, list) and source_ids else ""
        nested = node.get("children")
        nested_children = nested if isinstance(nested, list) else []
        if node_id:
            node["children"] = _restore_missing_structure_nodes(
                [item for item in nested_children if isinstance(item, dict)],
                parent_id=str(node_id),
                indexed=indexed,
                seen=seen,
            )
        restored.append(node)
    for node_id, item in indexed.items():
        if item["parent_id"] != parent_id or node_id in seen:
            continue
        seen.add(node_id)
        restored.append(
            {
                "text": item["text"],
                "source_ids": [node_id],
                "children": _restore_missing_structure_nodes(
                    [],
                    parent_id=node_id,
                    indexed=indexed,
                    seen=seen,
                ),
            }
        )
    return restored


def guard_optimized_tree(
    optimized: Dict[str, Any],
    *,
    original_spec: Dict[str, Any],
    diagram_type: str,
    policy: str,
    constraints: OptimizeDiagramConstraints,
) -> Dict[str, Any]:
    """Drop unsourced nodes and keep source_ids for a persist rewrite."""
    slug = normalize_diagram_type_slug(diagram_type)
    tree = build_optimize_source_tree(original_spec, slug)
    indexed = index_source_tree(tree)
    _aliased, aliases = alias_source_tree(tree)
    texts = [item["text"] for item in indexed.values() if item["text"]]
    max_chars = max((len(text) for text in texts), default=24)
    lock_nodes = policy == "structure" or constraints.keep_existing_nodes
    updated = dict(optimized)
    if slug not in ("mind_map", "tree_map"):
        return updated
    root_ids = _source_ids(updated, root=True, indexed=indexed, aliases=aliases) or ["topic"]
    if "topic" in indexed:
        root_ids = ["topic"]
    seen: set[str] = set(root_ids)
    topic = indexed.get("topic", {}).get("text") or strip_label(updated.get("topic"))
    if policy != "structure" and not constraints.lock_theme:
        rewritten = strip_label(updated.get("topic"))
        if rewritten and len(rewritten) <= max_chars:
            topic = rewritten
    children = _guard_mind_children(
        updated.get("children"),
        parent_id="topic",
        indexed=indexed,
        aliases=aliases,
        policy=policy,
        lock_nodes=lock_nodes,
        max_chars=max_chars,
        seen=seen,
    )
    if (policy == "structure" or constraints.lock_theme) and "topic" in indexed:
        topic = indexed["topic"]["text"]
        locked_children: List[Dict[str, Any]] = []
        for child in children:
            source_ids = child.get("source_ids")
            source_id = source_ids[0] if isinstance(source_ids, list) and source_ids else ""
            source = indexed.get(str(source_id))
            if source is None or source["parent_id"] != "topic":
                continue
            locked = dict(child)
            locked["text"] = source["text"]
            locked_children.append(locked)
        children = locked_children
        seen = {"topic"}
        _collect_source_ids(children, seen)
    if policy == "structure" or lock_nodes:
        children = _restore_missing_structure_nodes(
            children,
            parent_id="topic",
            indexed=indexed,
            seen=seen,
        )
    if policy == "structure" or constraints.lock_framework:
        depth_limit = max((item["depth"] for item in indexed.values()), default=1)
        children = _limit_depth(children, depth_limit - 1)
    return {"topic": topic, "children": children}


def guard_optimized_map(
    optimized: Dict[str, Any],
    *,
    original_spec: Dict[str, Any],
    diagram_type: str,
    policy: str,
    constraints: OptimizeDiagramConstraints,
) -> Dict[str, Any]:
    """Drop unsourced nodes and return a native mind-map spec."""
    guarded = guard_optimized_tree(
        optimized,
        original_spec=original_spec,
        diagram_type=diagram_type,
        policy=policy,
        constraints=constraints,
    )
    slug = normalize_diagram_type_slug(diagram_type)
    if slug not in ("mind_map", "tree_map"):
        return dict(optimized)
    return {
        "topic": guarded["topic"],
        "children": _strip_source_ids(guarded["children"]),
    }


def _collect_source_ids(children: Sequence[Dict[str, Any]], seen: set[str]) -> None:
    for child in children:
        raw = child.get("source_ids")
        if isinstance(raw, list):
            for item in raw:
                cleaned = str(item).strip()
                if cleaned:
                    seen.add(cleaned)
        nested = child.get("children")
        if isinstance(nested, list):
            _collect_source_ids([item for item in nested if isinstance(item, dict)], seen)


def _strip_source_ids(children: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    stripped: List[Dict[str, Any]] = []
    for child in children:
        node = {"text": child.get("text"), "children": []}
        nested = child.get("children")
        if isinstance(nested, list):
            node["children"] = _strip_source_ids([item for item in nested if isinstance(item, dict)])
        stripped.append(node)
    return stripped


def _limit_depth(children: Sequence[Dict[str, Any]], remaining: int) -> List[Dict[str, Any]]:
    limited: List[Dict[str, Any]] = []
    for child in children:
        node = dict(child)
        nested = node.get("children")
        if remaining <= 0:
            node["children"] = []
        elif isinstance(nested, list):
            node["children"] = _limit_depth(
                [item for item in nested if isinstance(item, dict)],
                remaining - 1,
            )
        limited.append(node)
    return limited
