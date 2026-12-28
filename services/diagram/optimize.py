"""
One-click diagram optimize with DashScope qwen3.8-flash.

The current canvas spec is the only starting point. Two policies:
structure (reorder / simplify, no new content) and content (rewrite with
teacher-selected constraints).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from agents.novak_concept_map.legacy_convert import (
    ensure_novak_concept_map_spec,
    is_concept_map_persist_spec,
)
from models.requests.requests_diagram_optimize import (
    DIAGRAM_OPTIMIZE_MODEL,
    OptimizeDiagramConstraints,
)
from services.diagram.optimize_apply import apply_optimize_constraints
from services.diagram.optimize_facts import collect_spec_labels
from services.diagram.optimize_guard import (
    extract_optimized_map,
    guard_optimized_map,
    guard_optimized_tree,
)
from services.diagram.optimize_persist import (
    can_project_optimize_tree,
    project_tree_onto_persist,
    rewrite_concept_map_persist_texts,
)
from services.diagram.optimize_prompt import build_optimize_prompts
from services.diagram.semantic_spec_validation import (
    normalize_diagram_type_slug,
    validate_semantic_spec,
)
from services.llm import llm_service
from services.showcase.ai_copy import parse_json_object
from services.utils.error_types import JSON_PARSE_ERRORS, LLM_CALL_FAILURES
from utils.auth.thinking_coin_config import THINKING_COIN_MODE_BATCH_INNER
from utils.chinese_language_policy import guard_user_visible
from utils.prompt_locale import resolve_output_language

logger = logging.getLogger(__name__)

DIAGRAM_OPTIMIZE_REQUEST_TYPE = "diagram_optimize"
_MAX_SPEC_CHARS = 120_000


def _ensure_spec_size(spec: Dict[str, Any]) -> None:
    encoded = json.dumps(spec, ensure_ascii=False)
    if len(encoded) > _MAX_SPEC_CHARS:
        raise ValueError("diagram_spec_too_large")


def _normalize_mind_children(children: Any) -> list[dict[str, Any]]:
    if not isinstance(children, list):
        return []
    normalized: list[dict[str, Any]] = []
    for child in children:
        if isinstance(child, str) and child.strip():
            normalized.append({"text": child.strip(), "children": []})
            continue
        if not isinstance(child, dict):
            continue
        text = str(child.get("text") or child.get("label") or child.get("name") or "").strip()
        if not text:
            continue
        normalized.append(
            {
                "text": text,
                "children": _normalize_mind_children(child.get("children")),
            }
        )
    return normalized


def normalize_optimized_spec(spec: Dict[str, Any], diagram_type: str) -> Dict[str, Any]:
    """Fill required native fields so the canvas loader can render the result."""
    slug = normalize_diagram_type_slug(diagram_type)
    updated = dict(spec)
    if slug in ("mind_map", "tree_map"):
        updated["children"] = _normalize_mind_children(updated.get("children"))
        if slug == "tree_map":
            updated.setdefault("dimension", "")
            updated.setdefault("alternative_dimensions", [])
    if slug == "circle_map" and "context" not in updated and "contexts" in updated:
        updated["context"] = updated.get("contexts")
    if slug == "brace_map":
        updated.setdefault("dimension", "")
        updated.setdefault("alternative_dimensions", [])
        parts = updated.get("parts")
        if isinstance(parts, list):
            cleaned_parts = []
            for part in parts:
                if isinstance(part, str) and part.strip():
                    cleaned_parts.append({"name": part.strip(), "subparts": []})
                elif isinstance(part, dict):
                    name = str(part.get("name") or part.get("text") or "").strip()
                    raw_subparts = part.get("subparts")
                    subparts = raw_subparts if isinstance(raw_subparts, list) else []
                    cleaned_sub = []
                    for sub in subparts:
                        if isinstance(sub, str) and sub.strip():
                            cleaned_sub.append({"name": sub.strip()})
                        elif isinstance(sub, dict):
                            sub_name = str(sub.get("name") or sub.get("text") or "").strip()
                            if sub_name:
                                cleaned_sub.append({"name": sub_name})
                    if name:
                        cleaned_parts.append({"name": name, "subparts": cleaned_sub})
            updated["parts"] = cleaned_parts
    if slug == "flow_map":
        updated.setdefault("substeps", [])
    if slug == "bridge_map":
        updated.setdefault("relating_factor", "as")
        updated.setdefault("dimension", "")
        updated.setdefault("alternative_dimensions", [])
        analogies = updated.get("analogies")
        if isinstance(analogies, list):
            cleaned = []
            for index, item in enumerate(analogies):
                if not isinstance(item, dict):
                    continue
                left = str(item.get("left") or "").strip()
                right = str(item.get("right") or "").strip()
                if left and right:
                    cleaned.append({"left": left, "right": right, "id": item.get("id", index)})
            updated["analogies"] = cleaned
    if slug == "concept_map":
        if is_concept_map_persist_spec(updated):
            updated["type"] = "concept_map"
            return updated
        return ensure_novak_concept_map_spec(updated)
    updated["type"] = slug
    return updated


async def optimize_diagram_spec(
    *,
    spec: Dict[str, Any],
    diagram_type: str,
    policy: str,
    constraints: OptimizeDiagramConstraints,
    language: Optional[str],
    user_id: Optional[int],
    organization_id: Optional[int],
    endpoint_path: str,
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Call qwen3.8-flash and return a constrained native diagram spec plus usage."""
    _ensure_spec_size(spec)
    slug = normalize_diagram_type_slug(diagram_type)
    if slug == "concept_map":
        spec = ensure_novak_concept_map_spec(spec)
    output_language = resolve_output_language(language, "zh")
    system_message, user_message = build_optimize_prompts(
        spec=spec,
        diagram_type=slug,
        policy=policy,
        constraints=constraints,
        language=output_language,
    )
    labels = collect_spec_labels(spec)
    max_tokens = min(8192, max(4000, 80 * max(len(labels), 1) + 2000))
    try:
        raw, usage = await llm_service.chat_with_usage(
            prompt=user_message,
            system_message=system_message,
            model=DIAGRAM_OPTIMIZE_MODEL,
            temperature=0.3,
            max_tokens=max_tokens,
            user_id=user_id,
            organization_id=organization_id,
            request_type=DIAGRAM_OPTIMIZE_REQUEST_TYPE,
            diagram_type=slug,
            endpoint_path=endpoint_path,
            use_knowledge_base=False,
            skip_load_balancing=True,
            response_format={"type": "json_object"},
            enable_thinking=False,
            thinking_coin_mode=THINKING_COIN_MODE_BATCH_INNER,
        )
        usage_data = usage if isinstance(usage, dict) else {}
    except LLM_CALL_FAILURES:
        logger.exception("[DiagramOptimize] llm chat failed model=%s", DIAGRAM_OPTIMIZE_MODEL)
        raise
    if isinstance(raw, list):
        raw = raw[0] if raw else ""
    try:
        parsed = parse_json_object(str(raw).strip())
    except JSON_PARSE_ERRORS as exc:
        logger.warning("[DiagramOptimize] model JSON was incomplete: %s", exc)
        raise ValueError("invalid_optimized_spec") from exc
    extracted = extract_optimized_map(parsed)
    if slug == "concept_map" and is_concept_map_persist_spec(spec):
        rewritten = rewrite_concept_map_persist_texts(
            spec,
            guard_optimized_tree(
                extracted,
                original_spec=spec,
                diagram_type=slug,
                policy=policy,
                constraints=constraints,
            ),
        )
        visible = guard_user_visible(rewritten)
        if not isinstance(visible, dict):
            raise ValueError("invalid_optimized_spec")
        return visible, usage_data
    if can_project_optimize_tree(spec, slug):
        projected = project_tree_onto_persist(
            spec,
            guard_optimized_tree(
                extracted,
                original_spec=spec,
                diagram_type=slug,
                policy=policy,
                constraints=constraints,
            ),
        )
        visible = guard_user_visible(projected)
        if not isinstance(visible, dict):
            raise ValueError("invalid_optimized_spec")
        return visible, usage_data
    guarded = guard_optimized_map(
        extracted,
        original_spec=spec,
        diagram_type=slug,
        policy=policy,
        constraints=constraints,
    )
    normalized = normalize_optimized_spec(guarded, slug)
    constrained = apply_optimize_constraints(
        normalized,
        diagram_type=slug,
        original_spec=spec,
        policy=policy,
        lock_theme=constraints.lock_theme,
        lock_framework=constraints.lock_framework,
        keep_existing_nodes=constraints.keep_existing_nodes,
    )
    ok, issues, _normalized_type = validate_semantic_spec(slug, constrained)
    if not ok:
        logger.warning("[DiagramOptimize] invalid spec issues=%s", issues)
        raise ValueError("invalid_optimized_spec")
    visible = guard_user_visible(constrained)
    if not isinstance(visible, dict):
        raise ValueError("invalid_optimized_spec")
    return visible, usage_data
