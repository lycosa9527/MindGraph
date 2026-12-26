"""
Apply original-diagram constraints to a model-produced native spec.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Set

from services.diagram.optimize_facts import (
    allowed_label_keys,
    collect_spec_labels,
    extract_framework_labels,
    extract_theme_fields,
    normalize_label,
)
from services.diagram.semantic_spec_validation import normalize_diagram_type_slug

_THEME_RESTORE = {
    "mind_map": ("topic",),
    "tree_map": ("topic",),
    "bubble_map": ("topic",),
    "circle_map": ("topic",),
    "concept_map": ("topic",),
    "brace_map": ("whole",),
    "flow_map": ("title",),
    "multi_flow_map": ("event",),
    "double_bubble_map": ("left", "right"),
}


def _as_text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _child_text(node: Dict[str, Any]) -> str:
    for key in ("text", "label", "name"):
        cleaned = _as_text(node.get(key))
        if cleaned:
            return cleaned
    return ""


def _set_child_text(node: Dict[str, Any], text: str) -> Dict[str, Any]:
    updated = dict(node)
    if "name" in updated and "text" not in updated and "label" not in updated:
        updated["name"] = text
    else:
        updated["text"] = text
        if "label" in updated:
            updated["label"] = text
    return updated


def restore_theme(spec: Dict[str, Any], diagram_type: str, theme: Dict[str, str]) -> Dict[str, Any]:
    """Write original topic fields back onto the optimized spec."""
    slug = normalize_diagram_type_slug(diagram_type)
    updated = dict(spec)
    for key in _THEME_RESTORE.get(slug, ("topic",)):
        original = theme.get(key) or theme.get("topic") or ""
        if original:
            updated[key] = original
    if slug == "bridge_map":
        factor = theme.get("relating_factor")
        if factor:
            updated["relating_factor"] = factor
    return updated


def _filter_string_list(items: Any, allowed: Set[str]) -> List[str]:
    if not isinstance(items, list):
        return []
    kept: List[str] = []
    for item in items:
        text = _as_text(item)
        if text and normalize_label(text) in allowed:
            kept.append(text)
    return kept


def _filter_mind_children(children: Any, allowed: Set[str]) -> List[Dict[str, Any]]:
    if not isinstance(children, list):
        return []
    kept: List[Dict[str, Any]] = []
    for child in children:
        if isinstance(child, str):
            text = child.strip()
            nested: List[Dict[str, Any]] = []
            node: Dict[str, Any] = {"text": text, "children": nested}
        elif isinstance(child, dict):
            text = _child_text(child)
            nested = _filter_mind_children(child.get("children"), allowed)
            node = _set_child_text(child, text)
            node["children"] = nested
        else:
            continue
        if normalize_label(text) in allowed:
            kept.append(node)
            continue
        kept.extend(nested)
    return kept


def drop_new_labels(
    spec: Dict[str, Any],
    diagram_type: str,
    original_labels: Sequence[str],
) -> Dict[str, Any]:
    """Keep only labels that already existed on the original diagram."""
    slug = normalize_diagram_type_slug(diagram_type)
    allowed = allowed_label_keys(original_labels)
    updated = dict(spec)
    if slug in ("mind_map", "tree_map"):
        updated["children"] = _filter_mind_children(updated.get("children"), allowed)
    elif slug == "bubble_map":
        updated["attributes"] = _filter_string_list(updated.get("attributes"), allowed)
    elif slug == "circle_map":
        context_items = updated.get("context") or updated.get("contexts")
        updated["context"] = _filter_string_list(context_items, allowed)
    elif slug == "double_bubble_map":
        for key in ("similarities", "left_differences", "right_differences"):
            updated[key] = _filter_string_list(updated.get(key), allowed)
    elif slug == "brace_map":
        parts = updated.get("parts")
        kept_parts: List[Dict[str, Any]] = []
        if isinstance(parts, list):
            for part in parts:
                if not isinstance(part, dict):
                    continue
                name = _child_text(part)
                subparts = part.get("subparts")
                kept_sub: List[Dict[str, Any]] = []
                if isinstance(subparts, list):
                    for sub in subparts:
                        sub_name = _child_text(sub) if isinstance(sub, dict) else _as_text(sub)
                        if sub_name and normalize_label(sub_name) in allowed:
                            kept_sub.append({"name": sub_name})
                if normalize_label(name) in allowed or kept_sub:
                    kept_name = name if normalize_label(name) in allowed else kept_sub[0]["name"]
                    kept_parts.append({"name": kept_name, "subparts": kept_sub})
        updated["parts"] = kept_parts
    elif slug == "flow_map":
        updated["steps"] = _filter_string_list(updated.get("steps"), allowed)
        groups = updated.get("substeps")
        kept_groups: List[Dict[str, Any]] = []
        if isinstance(groups, list):
            for group in groups:
                if not isinstance(group, dict):
                    continue
                step = _as_text(group.get("step"))
                subs = _filter_string_list(group.get("substeps"), allowed)
                if normalize_label(step) in allowed or subs:
                    kept_groups.append({"step": step, "substeps": subs})
        updated["substeps"] = kept_groups
    elif slug == "multi_flow_map":
        updated["causes"] = _filter_string_list(updated.get("causes"), allowed)
        updated["effects"] = _filter_string_list(updated.get("effects"), allowed)
    elif slug == "bridge_map":
        analogies = updated.get("analogies")
        kept_pairs: List[Dict[str, Any]] = []
        if isinstance(analogies, list):
            for index, item in enumerate(analogies):
                if not isinstance(item, dict):
                    continue
                left = _as_text(item.get("left"))
                right = _as_text(item.get("right"))
                if normalize_label(left) in allowed and normalize_label(right) in allowed:
                    kept_pairs.append({"left": left, "right": right, "id": item.get("id", index)})
        updated["analogies"] = kept_pairs
    elif slug == "concept_map":
        updated["concepts"] = _filter_string_list(updated.get("concepts"), allowed)
        rels = updated.get("relationships")
        kept_rels: List[Dict[str, Any]] = []
        concept_keys = allowed_label_keys(updated.get("concepts") or [])
        concept_keys.update(allowed)
        if isinstance(rels, list):
            for rel in rels:
                if not isinstance(rel, dict):
                    continue
                src = _as_text(rel.get("from"))
                dst = _as_text(rel.get("to"))
                if normalize_label(src) in concept_keys and normalize_label(dst) in concept_keys:
                    kept_rels.append(rel)
        updated["relationships"] = kept_rels
    return updated


def restore_framework(
    spec: Dict[str, Any],
    diagram_type: str,
    framework: Sequence[str],
    *,
    freeze_labels: bool,
) -> Dict[str, Any]:
    """Put original first-level labels back when the model drifted off the frame."""
    if not framework:
        return spec
    slug = normalize_diagram_type_slug(diagram_type)
    updated = dict(spec)
    original_keys = [normalize_label(item) for item in framework]
    if slug in ("mind_map", "tree_map"):
        children = updated.get("children")
        if not isinstance(children, list):
            return updated
        restored: List[Dict[str, Any]] = []
        used: set[str] = set()
        for child in children:
            if isinstance(child, str):
                node = {"text": child, "children": []}
            elif isinstance(child, dict):
                node = dict(child)
            else:
                continue
            key = normalize_label(_child_text(node))
            if key not in original_keys or key in used:
                continue
            used.add(key)
            label = framework[original_keys.index(key)]
            restored.append(_set_child_text(node, label if freeze_labels else _child_text(node)))
        for label in framework:
            key = normalize_label(label)
            if key not in used:
                restored.append({"text": label, "children": []})
        updated["children"] = restored
        return updated
    if slug == "bubble_map":
        if freeze_labels:
            updated["attributes"] = list(framework)
        return updated
    if slug == "circle_map":
        if freeze_labels:
            updated["context"] = list(framework)
        return updated
    if slug == "brace_map":
        raw_parts = updated.get("parts")
        parts = raw_parts if isinstance(raw_parts, list) else []
        by_name = {}
        for part in parts:
            if isinstance(part, dict):
                by_name[normalize_label(_child_text(part))] = part
        restored_parts = []
        for label in framework:
            existing = by_name.get(normalize_label(label))
            if isinstance(existing, dict):
                restored_parts.append({**existing, "name": label})
            else:
                restored_parts.append({"name": label, "subparts": []})
        updated["parts"] = restored_parts
        return updated
    if slug == "flow_map":
        if freeze_labels:
            updated["steps"] = list(framework)
        else:
            steps = updated.get("steps")
            if isinstance(steps, list) and len(steps) > len(framework):
                updated["steps"] = steps[: len(framework)]
        return updated
    if slug == "double_bubble_map" and len(framework) >= 2:
        updated["left"] = framework[0]
        updated["right"] = framework[1]
        return updated
    return updated


def _count_native_nodes(spec: Dict[str, Any]) -> int:
    return len(collect_spec_labels(spec))


def trim_extra_nodes(spec: Dict[str, Any], diagram_type: str, max_nodes: int) -> Dict[str, Any]:
    """Drop trailing leaves until the optimized spec is no larger than the original."""
    if max_nodes <= 0:
        return spec
    updated = dict(spec)
    slug = normalize_diagram_type_slug(diagram_type)

    def _trim_list(key: str) -> None:
        items = updated.get(key)
        if not isinstance(items, list):
            return
        while _count_native_nodes(updated) > max_nodes and items:
            items.pop()
        updated[key] = items

    if slug in ("bubble_map",):
        _trim_list("attributes")
    elif slug == "circle_map":
        _trim_list("context")
    elif slug == "multi_flow_map":
        _trim_list("effects")
        _trim_list("causes")
    elif slug == "concept_map":
        _trim_list("concepts")
    elif slug == "flow_map":
        _trim_list("steps")
    elif slug in ("mind_map", "tree_map"):
        children = updated.get("children")
        if isinstance(children, list):
            while _count_native_nodes(updated) > max_nodes and children:
                last = children[-1]
                nested = last.get("children") if isinstance(last, dict) else None
                if isinstance(nested, list) and nested:
                    nested.pop()
                else:
                    children.pop()
            updated["children"] = children
    return updated


def apply_optimize_constraints(
    spec: Dict[str, Any],
    *,
    diagram_type: str,
    original_spec: Dict[str, Any],
    policy: str,
    lock_theme: bool,
    lock_framework: bool,
    keep_existing_nodes: bool,
) -> Dict[str, Any]:
    """Clamp a model spec so it stays a revision of the original diagram."""
    slug = normalize_diagram_type_slug(diagram_type)
    original_labels = collect_spec_labels(original_spec)
    theme = extract_theme_fields(original_spec, slug)
    framework = extract_framework_labels(original_spec, slug)
    updated = dict(spec)
    structure_only = policy == "structure"
    if structure_only or keep_existing_nodes:
        if structure_only:
            updated = drop_new_labels(updated, slug, original_labels)
        else:
            updated = trim_extra_nodes(updated, slug, max(len(original_labels), 1))
    if structure_only or lock_theme:
        updated = restore_theme(updated, slug, theme)
    if (structure_only or lock_framework) and slug not in ("mind_map", "tree_map"):
        updated = restore_framework(
            updated,
            slug,
            framework,
            freeze_labels=structure_only,
        )
    updated["type"] = slug if slug != "mindmap" else "mind_map"
    return updated
