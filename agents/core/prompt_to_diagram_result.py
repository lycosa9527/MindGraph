"""
Normalize LLM output for prompt-to-diagram endpoints.

Expected shape: {"diagram_type": "...", "spec": {...}}
Some models return a bare spec dict without the wrapper.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from agents.novak_concept_map.legacy_convert import ensure_novak_concept_map_spec

_SPEC_SIGNATURES: tuple[tuple[str, frozenset[str]], ...] = (
    ("double_bubble_map", frozenset({"left", "right"})),
    ("bridge_map", frozenset({"analogies"})),
    ("flow_map", frozenset({"steps"})),
    ("multi_flow_map", frozenset({"event"})),
    ("brace_map", frozenset({"whole"})),
    ("circle_map", frozenset({"context"})),
    ("concept_map", frozenset({"concepts"})),
    ("mind_map", frozenset({"topic", "children"})),
    ("tree_map", frozenset({"topic", "children"})),
    ("bubble_map", frozenset({"topic"})),
)

_LLM_ERROR_KEYS = frozenset({"error", "message", "detail", "_error"})


def _canvas_nodes_look_like_concept_map(nodes: list[Any]) -> bool:
    """True when a persist spec carries Novak linking-phrase nodes."""
    for node in nodes:
        if not isinstance(node, dict):
            continue
        if str(node.get("type") or "") == "linking_phrase":
            return True
        data = node.get("data")
        if isinstance(data, dict) and data.get("novakRole") == "linking_phrase":
            return True
    return False


def _infer_diagram_type(spec: Dict[str, Any]) -> Optional[str]:
    nodes = spec.get("nodes")
    connections = spec.get("connections")
    if isinstance(nodes, list) and isinstance(connections, list):
        explicit = spec.get("type")
        if isinstance(explicit, str) and explicit.strip():
            return explicit.strip()
        if _canvas_nodes_look_like_concept_map(nodes):
            return "concept_map"
    keys = frozenset(spec.keys())
    for diagram_type, required in _SPEC_SIGNATURES:
        if required <= keys:
            if diagram_type == "tree_map" and "analogies" in keys:
                continue
            if diagram_type in ("mind_map", "tree_map") and "steps" in keys:
                continue
            return diagram_type
    if "title" in keys and "steps" in keys:
        return "flow_map"
    return None


def normalize_prompt_to_diagram_result(result: Any) -> Optional[Dict[str, Any]]:
    """
    Normalize prompt-to-diagram LLM JSON into {diagram_type, spec}.

    Returns None when result is not a dict or cannot be normalized.
    """
    if not isinstance(result, dict):
        return None

    if result.get("_error") == "non_json_response":
        return result

    if "spec" in result:
        normalized = dict(result)
        if not normalized.get("diagram_type"):
            spec = normalized.get("spec")
            if isinstance(spec, dict):
                inferred = _infer_diagram_type(spec)
                if inferred:
                    normalized["diagram_type"] = inferred
                else:
                    normalized["diagram_type"] = "bubble_map"
        return normalized

    if _LLM_ERROR_KEYS & frozenset(result.keys()) and len(result) <= 3:
        return None

    inferred = _infer_diagram_type(result)
    if inferred:
        return {"diagram_type": inferred, "spec": result}

    return None


def is_llm_clarification_dict(result: Dict[str, Any]) -> bool:
    """True when dict looks like an LLM error/clarification, not a diagram spec."""
    if result.get("_error") == "non_json_response":
        return True
    keys = frozenset(result.keys())
    if keys <= _LLM_ERROR_KEYS and bool(keys):
        return True
    if "error" in result and "spec" not in result:
        return True
    return False


_SCALAR_LABEL_KEYS = frozenset(
    {
        "topic",
        "left",
        "right",
        "whole",
        "event",
        "dimension",
        "title",
        "focus_question",
        "text",
        "label",
        "name",
    }
)

_BRANCH_TREE_KEYS = frozenset({"children", "leftBranches", "rightBranches"})

_STRING_LIST_KEYS = frozenset(
    {
        "attributes",
        "context",
        "concepts",
        "similarities",
        "left_differences",
        "right_differences",
        "leftDifferences",
        "rightDifferences",
        "causes",
        "effects",
        "steps",
        "substeps",
    }
)


def _coerce_label_value(value: Any) -> str:
    """Coerce a diagram label field to str (null/None → empty)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        nested = value.get("text", value.get("label", value.get("name")))
        if nested is not None and not isinstance(nested, (dict, list)):
            return _coerce_label_value(nested)
        return str(value)
    if isinstance(value, list):
        return " ".join(_coerce_label_value(item) for item in value if item is not None)
    return str(value)


def _coerce_string_list(value: Any) -> List[Any]:
    """Coerce list items that are labels; keep dict steps/children for nested pass."""
    if not isinstance(value, list):
        if value is None:
            return []
        return [_coerce_label_value(value)]
    coerced: List[Any] = []
    for item in value:
        if isinstance(item, dict):
            coerced.append(coerce_prompt_to_diagram_spec(item, ""))
        else:
            coerced.append(_coerce_label_value(item))
    return coerced


def _coerce_children(value: Any) -> List[Any]:
    if not isinstance(value, list):
        return []
    children: List[Any] = []
    for item in value:
        if isinstance(item, dict):
            children.append(coerce_prompt_to_diagram_spec(item, ""))
        else:
            children.append({"text": _coerce_label_value(item)})
    return children


def _coerce_analogies(value: Any) -> List[Any]:
    if not isinstance(value, list):
        return []
    analogies: List[Any] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        for key in ("left", "right", "a", "b"):
            if key in row:
                row[key] = _coerce_label_value(row.get(key))
        analogies.append(row)
    return analogies


def _is_mind_map_type(diagram_type: str) -> bool:
    return diagram_type in ("mind_map", "mindmap")


def _coerce_side_value(value: Any, diagram_type: str) -> Any:
    """Keep mind-map left/right branch arrays; scalars stay labels (double-bubble)."""
    if isinstance(value, list) and (_is_mind_map_type(diagram_type) or any(isinstance(item, dict) for item in value)):
        return _coerce_children(value)
    return _coerce_label_value(value)


def coerce_prompt_to_diagram_spec(spec: Any, diagram_type: str = "") -> Dict[str, Any]:
    """Coerce LLM label fields to strings so Vue Flow ``.trim`` never sees numbers/objects.

    Safe to call on nested children dicts (``diagram_type`` may be empty).
    Canvas Persist Specs (``nodes[]`` + ``connections[]``) are passed through verbatim
    with only top-level scalar metadata strings coerced.
    """
    if not isinstance(spec, dict):
        return {}
    if isinstance(spec.get("nodes"), list) and isinstance(spec.get("connections"), list):
        out_canvas = dict(spec)
        for key in ("topic", "focus_question", "title"):
            if key in out_canvas:
                out_canvas[key] = _coerce_label_value(out_canvas.get(key))
        if diagram_type == "concept_map" or out_canvas.get("type") == "concept_map":
            return ensure_novak_concept_map_spec(out_canvas)
        return out_canvas
    out = dict(spec)
    for key in list(out.keys()):
        if key in ("left", "right"):
            out[key] = _coerce_side_value(out.get(key), diagram_type)
        elif key in _SCALAR_LABEL_KEYS:
            out[key] = _coerce_label_value(out.get(key))
        elif key in _STRING_LIST_KEYS:
            out[key] = _coerce_string_list(out.get(key))
        elif key in _BRANCH_TREE_KEYS:
            out[key] = _coerce_children(out.get(key))
        elif key == "analogies":
            out[key] = _coerce_analogies(out.get(key))
        elif key == "relationships" and isinstance(out.get(key), list):
            rels: List[Any] = []
            for rel in out[key]:
                if not isinstance(rel, dict):
                    continue
                row = dict(rel)
                for rel_key in ("from", "to", "label", "text"):
                    if rel_key in row:
                        row[rel_key] = _coerce_label_value(row.get(rel_key))
                rels.append(row)
            out[key] = rels
    if diagram_type == "concept_map":
        return ensure_novak_concept_map_spec(out)
    return out
