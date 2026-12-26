"""One-click diagram optimize stays on qwen3.8-flash and original-map constraints."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from models.requests.requests_diagram_optimize import (
    DIAGRAM_OPTIMIZE_MODEL,
    OptimizeDiagramConstraints,
    OptimizeDiagramRequest,
)
from routers.api.diagram_optimize import router
from services.diagram.optimize import build_optimize_prompts, optimize_diagram_spec
from services.diagram.optimize_apply import apply_optimize_constraints
from services.diagram.optimize_facts import collect_spec_labels, extract_framework_labels
from utils.auth.thinking_coin_config import STANDARD_REQUEST_TYPES


def _mind_map_spec() -> dict:
    return {
        "type": "mind_map",
        "topic": "光合作用",
        "children": [
            {"text": "原料", "children": [{"text": "二氧化碳", "children": []}]},
            {"text": "条件", "children": [{"text": "光照", "children": []}]},
        ],
    }


def test_optimize_uses_qwen38_flash() -> None:
    """Optimize is pinned to the current Qwen flash model."""
    assert DIAGRAM_OPTIMIZE_MODEL == "qwen3.8-flash"


def test_optimize_bills_standard_tier() -> None:
    """Optimize spend uses the standard-turn coin price."""
    assert "diagram_optimize" in STANDARD_REQUEST_TYPES


def test_content_policy_requires_a_constraint() -> None:
    """Content optimize cannot run with every constraint unchecked."""
    with pytest.raises(ValueError):
        OptimizeDiagramRequest.model_validate(
            {
                "spec": _mind_map_spec(),
                "diagram_type": "mind_map",
                "policy": "content",
                "constraints": {
                    "lock_theme": False,
                    "lock_framework": False,
                    "keep_existing_nodes": False,
                    "lock_knowledge": False,
                },
            }
        )


def test_structure_prompt_forbids_new_content() -> None:
    """Structure policy tells the model to stay on original labels."""
    system_message, user_message = build_optimize_prompts(
        spec=_mind_map_spec(),
        diagram_type="mind_map",
        policy="structure",
        constraints=OptimizeDiagramConstraints(
            lock_theme=True,
            lock_framework=True,
            keep_existing_nodes=True,
        ),
        language="zh",
    )
    assert "思维导图受约束优化器" in system_message
    assert "reorder_only" in system_message
    assert "source_ids" in system_message
    assert "光合作用" in user_message
    assert "二氧化碳" in user_message


def test_structure_apply_drops_invented_nodes_and_restores_theme() -> None:
    """A structure pass cannot keep a new topic or a new branch label."""
    original = _mind_map_spec()
    drifted = {
        "topic": "呼吸作用",
        "children": [
            {"text": "原料", "children": [{"text": "二氧化碳", "children": []}]},
            {"text": "新编内容", "children": []},
            {"text": "条件", "children": [{"text": "光照", "children": []}]},
        ],
    }
    result = apply_optimize_constraints(
        drifted,
        diagram_type="mind_map",
        original_spec=original,
        policy="structure",
        lock_theme=True,
        lock_framework=True,
        keep_existing_nodes=True,
    )
    assert result["topic"] == "光合作用"
    labels = collect_spec_labels(result)
    assert "新编内容" not in labels
    assert extract_framework_labels(result, "mind_map") == ["原料", "条件"]


@pytest.mark.asyncio
async def test_optimize_diagram_spec_calls_flash_and_clamps() -> None:
    """The service asks qwen3.8-flash, then clamps the returned spec."""
    chat = AsyncMock(
        return_value=(
            '{"optimized_map":{"topic":"呼吸作用","topic_source_ids":["topic"],'
            '"children":['
            '{"text":"条件","source_ids":["c1"],"children":['
            '{"text":"光照","source_ids":["c1.0"],"children":[]}]},'
            '{"text":"原料","source_ids":["c0"],"children":['
            '{"text":"二氧化碳","source_ids":["c0.0"],"children":[]}]},'
            '{"text":"叶绿体","source_ids":["invented"],"children":[]}]},'
            '"diff":[],"compliance_check":{},"warnings":[],"change_reasons":[]}',
            {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
        )
    )
    with patch("services.diagram.optimize.llm_service.chat_with_usage", chat):
        result, _usage = await optimize_diagram_spec(
            spec=_mind_map_spec(),
            diagram_type="mind_map",
            policy="structure",
            constraints=OptimizeDiagramConstraints(
                lock_theme=True,
                lock_framework=True,
                keep_existing_nodes=True,
            ),
            language="zh",
            user_id=1,
            organization_id=2,
            endpoint_path="/api/canvas/optimize_diagram",
        )
    assert chat.await_args is not None
    kwargs = chat.await_args.kwargs
    assert kwargs["model"] == "qwen3.8-flash"
    assert result["topic"] == "光合作用"
    assert "叶绿体" not in collect_spec_labels(result)
    assert extract_framework_labels(result, "mind_map") == ["条件", "原料"]


@pytest.mark.asyncio
async def test_persist_optimize_keeps_ids_and_original_punctuation() -> None:
    """A canvas spec keeps node ids and fullwidth punctuation after a reorder."""
    original = {
        "type": "mind_map",
        "nodes": [
            {"id": "topic", "text": "第11章：诗歌", "type": "topic"},
            {"id": "branch-a", "text": "一、认知", "type": "branch"},
            {"id": "branch-b", "text": "二、意象", "type": "branch"},
        ],
        "connections": [
            {"id": "e-a", "source": "topic", "target": "branch-a"},
            {"id": "e-b", "source": "topic", "target": "branch-b"},
        ],
        "_mindmap_theme": "ink",
    }
    chat = AsyncMock(
        return_value=(
            '{"optimized_map":{"topic":"诗歌","topic_source_ids":["topic"],'
            '"children":['
            '{"text":"二、意象","source_ids":["branch-b"],"children":[]},'
            '{"text":"一、认知","source_ids":["branch-a"],"children":[]}'
            ']},"diff":[],"compliance_check":{},"warnings":[],"change_reasons":[]}',
            {"prompt_tokens": 8, "completion_tokens": 12, "total_tokens": 20},
        )
    )
    with patch("services.diagram.optimize.llm_service.chat_with_usage", chat):
        result, _usage = await optimize_diagram_spec(
            spec=original,
            diagram_type="mind_map",
            policy="structure",
            constraints=OptimizeDiagramConstraints(
                lock_theme=True,
                lock_framework=True,
                keep_existing_nodes=True,
            ),
            language="zh",
            user_id=None,
            organization_id=None,
            endpoint_path="/api/canvas/optimize_diagram",
        )
    nodes = {node["id"]: node["text"] for node in result["nodes"]}
    assert nodes["topic"] == "第11章：诗歌"
    assert nodes["branch-a"] == "一、认知"
    assert nodes["branch-b"] == "二、意象"
    assert result["_mindmap_theme"] == "ink"
    targets = [item["target"] for item in result["connections"]]
    assert targets == ["branch-b", "branch-a"]


def test_optimize_route_is_registered() -> None:
    """POST /canvas/optimize_diagram is mounted on the canvas optimize router."""
    paths = {getattr(route, "path", "") for route in router.routes}
    assert "/canvas/optimize_diagram" in paths
