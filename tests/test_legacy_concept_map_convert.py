"""Compile leftover concept-map templates into the Novak persist spec."""

from __future__ import annotations

from agents.core.prompt_to_diagram_result import coerce_prompt_to_diagram_spec
from agents.novak_concept_map.legacy_convert import (
    blank_novak_concept_map_spec,
    ensure_novak_concept_map_spec,
    is_concept_map_persist_spec,
    relationships_from_concept_map_spec,
)
from services.diagram.optimize_persist import rewrite_concept_map_persist_texts
from services.knowledge.vision_diagram_spec import sanitize_diagram_spec
from services.learning_space.blank_spec import blank_spec_for_type


def test_blank_learning_space_concept_map_is_persist() -> None:
    """Homework blanks start as a Novak focus banner."""
    spec = blank_spec_for_type("单元练习", "concept_map")
    assert spec["type"] == "concept_map"
    assert is_concept_map_persist_spec(spec)
    assert spec["nodes"][0]["id"] == "focus-question"


def test_legacy_template_compiles_to_linking_phrases() -> None:
    """A triple template becomes a persist canvas with linking-phrase nodes."""
    spec = ensure_novak_concept_map_spec(
        {
            "topic": "水循环",
            "concepts": ["蒸发", "降水"],
            "relationships": [{"from": "蒸发", "to": "降水", "label": "形成"}],
        }
    )
    assert spec["type"] == "concept_map"
    assert any(node.get("type") == "linking_phrase" for node in spec["nodes"])
    rels = relationships_from_concept_map_spec(spec)
    assert rels
    assert rels[0]["label"] == "形成"


def test_coerce_prompt_to_diagram_converts_legacy_concept_map() -> None:
    """Prompt-to-diagram output is stored as a Novak persist spec."""
    coerced = coerce_prompt_to_diagram_spec(
        {
            "topic": "四季",
            "concepts": ["太阳光照", "温度变化"],
            "relationships": [{"from": "太阳光照", "to": "温度变化", "label": "导致"}],
        },
        "concept_map",
    )
    assert coerced["type"] == "concept_map"
    assert isinstance(coerced.get("nodes"), list)
    assert isinstance(coerced.get("connections"), list)


def test_vision_sanitize_emits_persist_concept_map() -> None:
    """Hand-drawn / photo concept maps leave sanitizer as persist specs."""
    sanitized = sanitize_diagram_spec(
        "concept_map",
        {
            "topic": "水循环",
            "concepts": ["蒸发", "降水"],
            "relationships": [{"from": "蒸发", "to": "降水", "label": "形成"}],
        },
    )
    assert sanitized is not None
    assert sanitized["type"] == "concept_map"
    assert sanitized["nodes"]


def test_optimize_rewrite_keeps_bipartite_connections() -> None:
    """Optimize rewrites labels and keeps concept-to-phrase edges."""
    original = ensure_novak_concept_map_spec(
        {
            "topic": "水循环",
            "concepts": ["蒸发", "降水"],
            "relationships": [{"from": "蒸发", "to": "降水", "label": "形成"}],
        }
    )
    concept = next(node for node in original["nodes"] if node.get("type") == "branch")
    rewritten = rewrite_concept_map_persist_texts(
        original,
        {
            "topic": "水循环过程",
            "children": [{"text": "蒸发作用", "source_ids": [concept["id"]], "children": []}],
        },
    )
    assert rewritten["connections"] == original["connections"]
    updated = next(node for node in rewritten["nodes"] if node["id"] == concept["id"])
    assert updated["text"] == "蒸发作用"


def test_blank_helper_has_focus_banner_only() -> None:
    """Empty concept maps keep a single focus-question node."""
    spec = blank_novak_concept_map_spec("为什么会下雨？")
    assert len(spec["nodes"]) == 1
    assert not spec["connections"]
