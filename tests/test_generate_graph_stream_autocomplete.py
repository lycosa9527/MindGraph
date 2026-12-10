"""Tests for auto-complete generate_graph SSE stream and LLM phase dispatch."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from agents.core.llm_spec_stream import dispatch_llm_chat
from agents.mind_maps.mind_map_agent import MindMapAgent
from models import GenerateRequest
from models.common import DiagramType, LLMModel
from routers.api.diagram_generation import _build_workflow_kwargs, _stream_generate_graph_events


async def _fake_chat_stream(**_kwargs: Any):
    yield {"type": "token", "content": "{"}
    yield {"type": "token", "content": '"topic": "T"'}
    yield {"type": "token", "content": "}"}


@pytest.mark.asyncio
async def test_dispatch_llm_chat_emits_waiting_then_streaming() -> None:
    """Streaming chat emits waiting then streaming phase events."""
    phases: list[str] = []

    async def phase_emit(event: str) -> None:
        phases.append(event)

    with patch(
        "agents.core.llm_spec_stream.llm_service.chat_stream",
        side_effect=_fake_chat_stream,
    ):
        result = await dispatch_llm_chat(
            phase_emit=phase_emit,
            prompt="test",
            model="qwen",
        )

    assert phases == ["waiting", "streaming"]
    assert result == '{"topic": "T"}'


@pytest.mark.asyncio
async def test_dispatch_llm_chat_without_phase_emit_uses_blocking_chat() -> None:
    """Without phase_emit, dispatch uses blocking chat instead of stream."""
    with patch(
        "agents.core.llm_spec_stream.llm_service.chat",
        new=AsyncMock(return_value='{"topic": "X"}'),
    ) as mock_chat:
        result = await dispatch_llm_chat(
            phase_emit=None,
            prompt="test",
            model="qwen",
        )

    mock_chat.assert_awaited_once()
    assert result == '{"topic": "X"}'
    await_args = mock_chat.await_args
    assert await_args is not None
    assert await_args.kwargs.get("response_format") == {"type": "json_object"}


@pytest.mark.asyncio
async def test_dispatch_llm_chat_strips_phase_emit_from_llm_kwargs() -> None:
    """phase_emit is not forwarded to the underlying LLM client."""
    captured: dict[str, Any] = {}

    async def fake_stream(**kwargs: Any):
        captured.update(kwargs)
        yield {"type": "token", "content": "ok"}

    async def phase_emit(_event: str) -> None:
        return None

    with patch(
        "agents.core.llm_spec_stream.llm_service.chat_stream",
        side_effect=fake_stream,
    ):
        await dispatch_llm_chat(
            phase_emit=phase_emit,
            prompt="test",
            model="qwen",
            user_id=1,
        )

    assert "phase_emit" not in captured
    assert captured.get("user_id") == 1
    assert captured.get("response_format") == {"type": "json_object"}


@pytest.mark.asyncio
async def test_dispatch_llm_chat_can_disable_structured_json() -> None:
    """Classification-style calls can opt out of json_object response_format."""
    captured: dict[str, Any] = {}

    async def fake_chat(**kwargs: Any) -> str:
        captured.update(kwargs)
        return "mind_map"

    with patch(
        "agents.core.llm_spec_stream.llm_service.chat",
        new=AsyncMock(side_effect=fake_chat),
    ):
        await dispatch_llm_chat(
            phase_emit=None,
            prompt="test",
            model="qwen",
            structured_json=False,
        )

    assert "response_format" not in captured


@pytest.mark.asyncio
async def test_mind_map_agent_passes_phase_emit_to_dispatch() -> None:
    """MindMapAgent forwards phase_emit through dispatch_llm_chat."""
    phases: list[str] = []

    async def phase_emit(event: str) -> None:
        phases.append(event)

    async def fake_dispatch(**kwargs: Any) -> str:
        emit = kwargs.get("phase_emit")
        assert emit is not None
        await emit("waiting")
        await emit("streaming")
        return (
            '{"topic":"T","children":['
            '{"text":"A","children":[{"text":"a1"}]},'
            '{"text":"B","children":[{"text":"b1"}]},'
            '{"text":"C","children":[{"text":"c1"}]},'
            '{"text":"D","children":[{"text":"d1"}]}'
            "]}"
        )

    agent = MindMapAgent(model="qwen")
    with patch(
        "agents.mind_maps.mind_map_agent.dispatch_llm_chat",
        new=AsyncMock(side_effect=fake_dispatch),
    ):
        result = await agent.generate_graph(
            "photosynthesis",
            "en",
            phase_emit=phase_emit,
        )

    assert result["success"] is True
    assert phases == ["waiting", "streaming"]


@pytest.mark.asyncio
async def test_mind_map_agent_uses_fixed_children_prompt_for_case2() -> None:
    """Fixed children structure selects the fixed_children prompt template."""
    captured: dict[str, Any] = {}

    def fake_get_prompt(_diagram_type: str, _language: str, prompt_type: str) -> str:
        captured["prompt_type"] = prompt_type
        return "system prompt"

    async def fake_dispatch(**_kwargs: Any) -> str:
        return (
            '{"topic":"北京三日游计划","children":['
            '{"text":"衣","children":[]},'
            '{"text":"食","children":[]},'
            '{"text":"住","children":[]},'
            '{"text":"行","children":[]}'
            "]}"
        )

    agent = MindMapAgent(model="qwen")
    with patch("agents.mind_maps.mind_map_agent.get_prompt", side_effect=fake_get_prompt):
        with patch(
            "agents.mind_maps.mind_map_agent.dispatch_llm_chat",
            new=AsyncMock(side_effect=fake_dispatch),
        ):
            result = await agent.generate_graph(
                "北京三日游计划",
                "zh",
                structure_mode="fixed",
                fixed_nodes={"children": ["衣", "食", "住", "行"]},
            )

    assert captured.get("prompt_type") == "fixed_children"
    assert result["success"] is True


@pytest.mark.asyncio
async def test_stream_generate_graph_events_phase_order() -> None:
    """Autocomplete SSE stream emits accepted, waiting, streaming, then complete."""
    prepared = {
        "lang": "en",
        "prompt": "photosynthesis",
        "request_id": "gen_test",
        "llm_model": "qwen",
        "language": "en",
        "user_id": None,
        "organization_id": None,
        "request_type": "autocomplete",
        "endpoint_path": "/api/generate_graph/stream",
        "req": None,
        "current_user": None,
        "workflow_kwargs": {"user_prompt": "photosynthesis", "language": "en", "model": "qwen"},
    }

    async def fake_workflow(**kwargs: Any) -> dict[str, Any]:
        assert kwargs.get("user_prompt") == "photosynthesis"
        phase_emit = kwargs.get("phase_emit")
        assert phase_emit is not None
        await phase_emit("waiting")
        await phase_emit("streaming")
        return {
            "success": True,
            "spec": {"topic": "Photosynthesis", "children": [{"text": "Light", "children": []}]},
            "diagram_type": "mindmap",
            "language": "en",
        }

    async def fake_finalize(result: dict[str, Any], _prepared: dict[str, Any]) -> dict[str, Any]:
        result["llm_model"] = _prepared["llm_model"]
        result["request_id"] = _prepared["request_id"]
        return result

    events: list[dict[str, Any]] = []
    with patch(
        "routers.api.diagram_generation.run_generate_pipeline",
        new=AsyncMock(side_effect=fake_workflow),
    ):
        with patch(
            "routers.api.diagram_generation._finalize_generate_graph_result",
            new=AsyncMock(side_effect=fake_finalize),
        ):
            async for chunk in _stream_generate_graph_events(prepared):
                if chunk.startswith("data: "):
                    events.append(json.loads(chunk.removeprefix("data: ").strip()))

    assert events[0]["event"] == "accepted"
    assert [e["event"] for e in events[1:-1]] == ["waiting", "streaming"]
    assert events[-1]["event"] == "complete"
    assert events[-1]["success"] is True
    assert events[-1]["diagram_type"] == "mindmap"


def test_build_workflow_kwargs_uses_user_prompt_not_prompt() -> None:
    """Workflow kwargs use user_prompt and omit the raw prompt field."""
    req = GenerateRequest.model_validate(
        {
            "prompt": "circle topic",
            "diagram_type": DiagramType.CIRCLE_MAP,
            "language": "zh",
            "llm": LLMModel.QWEN,
            "request_type": "autocomplete",
            "locked_topic": "circle topic",
        }
    )
    prepared = {
        "prompt": "circle topic",
        "language": "zh",
        "llm_model": "qwen",
        "user_id": 3,
        "organization_id": None,
        "request_type": "autocomplete",
        "endpoint_path": "/api/generate_graph/stream",
        "secondary_language": None,
    }
    kwargs = _build_workflow_kwargs(req, prepared)
    assert kwargs["user_prompt"] == "circle topic"
    assert "prompt" not in kwargs
    assert kwargs["forced_diagram_type"] == "circle_map"
    assert kwargs["model"] == "qwen"
    assert kwargs["locked_topic"] == "circle topic"
    assert kwargs["generation_instructions"] is None


def test_build_workflow_kwargs_forwards_generation_instructions() -> None:
    """专业内容 must stay a first-class workflow kwarg for subgraph expand."""
    req = GenerateRequest.model_validate(
        {
            "prompt": "中心主题：光合作用\n要扩展的分支：光反应",
            "diagram_type": DiagramType.MIND_MAP,
            "language": "zh",
            "llm": LLMModel.QWEN,
            "request_type": "autocomplete",
            "expand_branch": "光反应",
            "mind_map_topic": "光合作用",
            "generation_instructions": "请按「小学」专业程度生成内容。",
        }
    )
    prepared = {
        "prompt": "中心主题：光合作用\n要扩展的分支：光反应",
        "language": "zh",
        "llm_model": "qwen",
        "user_id": 3,
        "organization_id": None,
        "request_type": "autocomplete",
        "endpoint_path": "/api/generate_graph",
        "secondary_language": None,
    }
    kwargs = _build_workflow_kwargs(req, prepared)
    assert kwargs["expand_branch"] == "光反应"
    assert kwargs["generation_instructions"] == "请按「小学」专业程度生成内容。"
    assert kwargs["is_learning_sheet"] is None


def test_build_workflow_kwargs_forwards_learning_sheet_flag() -> None:
    """Gallery prepare must keep is_learning_sheet after 半成品 is stripped."""
    req = GenerateRequest.model_validate(
        {
            "prompt": "茶叶",
            "diagram_type": DiagramType.MIND_MAP,
            "language": "zh",
            "llm": LLMModel.QWEN,
        }
    )
    prepared = {
        "prompt": "茶叶",
        "language": "zh",
        "llm_model": "qwen",
        "user_id": 3,
        "organization_id": None,
        "request_type": "diagram_generation",
        "endpoint_path": "/api/generate_graph",
        "is_learning_sheet": True,
        "secondary_language": None,
    }
    kwargs = _build_workflow_kwargs(req, prepared)
    assert kwargs["is_learning_sheet"] is True


@pytest.mark.asyncio
async def test_stream_cache_hit_emits_accepted_then_complete() -> None:
    """Org cache hit skips the LLM pipeline and still finishes the SSE contract."""
    req = GenerateRequest.model_validate(
        {
            "prompt": "aaa",
            "language": "zh",
            "llm": LLMModel.QWEN,
            "request_type": "diagram_generation",
        }
    )
    prepared = {
        "lang": "zh",
        "prompt": "aaa",
        "request_id": "gen_cache_hit",
        "llm_model": "qwen",
        "language": "zh",
        "user_id": 11,
        "organization_id": 11,
        "request_type": "diagram_generation",
        "endpoint_path": "/api/generate_graph/stream",
        "generation_instructions": None,
        "is_learning_sheet": False,
        "req": req,
        "current_user": None,
        "workflow_kwargs": {"user_prompt": "aaa", "language": "zh", "model": "qwen"},
    }
    cached = {
        "success": True,
        "spec": {"topic": "aaa", "children": []},
        "diagram_type": "mind_map",
        "language": "zh",
    }

    async def fake_finalize(result: dict[str, Any], _prepared: dict[str, Any]) -> dict[str, Any]:
        result["llm_model"] = _prepared["llm_model"]
        result["request_id"] = _prepared["request_id"]
        return result

    pipeline = AsyncMock()
    events: list[dict[str, Any]] = []
    with (
        patch(
            "services.diagram.generation_result_cache.get_cached_generation_result",
            new=AsyncMock(return_value=cached),
        ),
        patch(
            "routers.api.diagram_generation.run_generate_pipeline",
            new=pipeline,
        ),
        patch(
            "routers.api.diagram_generation._finalize_generate_graph_result",
            new=AsyncMock(side_effect=fake_finalize),
        ),
    ):
        async for chunk in _stream_generate_graph_events(prepared):
            if chunk.startswith("data: "):
                events.append(json.loads(chunk.removeprefix("data: ").strip()))

    pipeline.assert_not_awaited()
    assert [item["event"] for item in events] == ["accepted", "complete"]
    assert events[-1]["spec"]["topic"] == "aaa"
    assert events[-1]["request_id"] == "gen_cache_hit"
    assert events[-1]["cached"] is True
