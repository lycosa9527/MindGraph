"""Exercise real AgentScope streaming without contacting a provider or a school."""

import asyncio
import json
from typing import get_args
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from models.domain.auth import User
from routers.api.mindagent import ops
from services.mindagent import runtime
from services.mindagent.agents import MODEL, Specialist, llm_service
from services.mindagent.library_search import Passage
from services.mindagent.models import Message, Thread
from services.mindagent.monitor import Node, Timeline
from services.mindagent.prompts import DEFAULTS, Publish, initial_release
from services.mindagent.skills import MAPS, TEACHING, Focus


def _teacher() -> User:
    return User(id=1, organization_id=2, role="teacher")


def test_cluster_catalog_matches_runtime_contracts() -> None:
    """Every node is either a prompt-bearing agent or a context service."""
    cluster = asyncio.run(ops.cluster())
    agents = cluster["agents"]
    assert cluster["model"] == MODEL
    assert agents.keys() == DEFAULTS.keys()
    assert set(cluster["services"]) == set(get_args(Node)) - agents.keys()
    assert not agents["coordinator"]
    for node, skills in (("teaching", TEACHING), ("diagram", MAPS)):
        assert {mode["id"] for mode in agents[node]} == set(skills)
        assert all(set(mode) == {"id", "en", "zh"} for mode in agents[node])


def test_stream_protocol(monkeypatch: pytest.MonkeyPatch) -> None:
    """A real agent must stream deltas once, hide reasoning and report usage."""

    async def provider(**kwargs):
        assert kwargs["user_id"] == 1 and kwargs["organization_id"] == 2
        assert not kwargs["use_knowledge_base"] and not kwargs["enable_thinking"]
        assert kwargs["messages"][-1]["content"].endswith('"}')
        yield {"type": "thinking", "content": "hidden"}
        yield {"type": "token", "content": "Hello"}
        yield {"type": "token", "content": " teacher"}
        yield {"type": "usage", "usage": {"prompt_tokens": 12, "completion_tokens": 2}}

    monkeypatch.setattr(llm_service, "chat_stream", provider)
    agent = Specialist(_teacher(), "teaching", DEFAULTS["teaching"])
    assert asyncio.run(agent.complete({"message": "hello"})) == "Hello teacher"
    assert (agent.account.input_tokens, agent.account.output_tokens) == (12, 2)


def test_release_and_routing_constraints() -> None:
    """Prompt edits and routing cannot create a tool or change an owner."""
    for bundle in ({}, {**DEFAULTS, "write": "new"}, {**DEFAULTS, "diagram": "{{private}}"}):
        with pytest.raises(ValidationError):
            Publish(base_version=0, reason="change", templates=bundle)
    with pytest.raises(ValidationError):
        runtime.TurnInput.model_validate({"message": "hello", "user_id": 123})
    assert runtime.parse_plan("invalid", "plants").search == "plants"
    assert runtime.parse_plan('{"search":"roots","focus":"lesson"}', "plants").search == "roots"


def test_follow_up_preserves_the_last_activity_and_teacher_constraints() -> None:
    """The end of a long lesson and follow-up question must not disappear."""
    history = [
        Message(role="user", content="Plan a lesson"),
        Message(role="assistant", content="Opening" + "x" * 4100 + "Exit ticket"),
        Message(role="user", content="y" * 2000 + "Only revise the exit ticket"),
        Message(role="assistant", content="Updated ticket"),
    ]
    assert runtime.recent_history(history) == [{"role": row.role, "text": row.content} for row in history]
    history[-1].content = "start" + "a" * 28000 + "end"
    question, answer = runtime.recent_history(history)
    assert question["text"] == history[-2].content
    assert answer["text"].startswith("start") and answer["text"].endswith("end")
    assert "[…]" in answer["text"] and len(question["text"]) + len(answer["text"]) == 25600


def test_source_notes_use_structured_offsets() -> None:
    """Title delimiters cannot strip the range or include the original excerpt in the footer."""
    evidence = [Passage(9, "Unit (1): [Lab]", 2, "private excerpt")]
    notes = runtime.source_notes("Use [1] and [12].", evidence, "en")
    assert r"Unit (1): \[Lab\] (chars 3-17)" in notes and "private excerpt" not in notes
    assert "Unverified citations: [12]" in notes
    assert not runtime.source_notes("[1](https://example.com) ![1](img)", evidence, "en")


def test_map_proposals_only_for_compatible_state() -> None:
    """Treat unsupported, ambiguous and old coordinator outputs as advice."""
    request = runtime.TurnInput(message="How do I draw a map?")
    existing = {"nodes": [{"id": "root"}]}
    for raw in ('{"search":""}', '{"search":"","action":"apply"}', '{"search":"","action":"answer"}', "bad"):
        plan = runtime.parse_plan(raw, request.message)
        assert plan.route(request, {}).responder == plan.route(request, existing).responder == "teaching"
    create = runtime.parse_plan('  ```json\n{"search":"","action":"create_map"}\n```  ', "Draw a mind map")
    edit = runtime.Plan(search="", action="edit_map")
    assert create.route(request, {}).skill == MAPS["create_map"]
    assert create.route(request, existing).reason == "incompatible"
    assert edit.route(request, existing).skill == MAPS["edit_map"]
    assert edit.route(request, {}).responder == "teaching"
    assert edit.route(request, {**existing, "pending": {"id": "old"}}).reason == "pending"
    explicit = runtime.TurnInput(message="Roots", diagram=True)
    assert runtime.Plan(search="").route(explicit, {}).action == "create_map"
    assert runtime.Plan(search="").route(explicit, existing).action == "edit_map"


def test_teaching_skills_use_one_agent_and_no_extra_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep skill instructions in system context and sensitive input outside run history."""
    assert set(TEACHING) == set(get_args(Focus))
    calls = []

    async def provider(**kwargs):
        calls.append(kwargs["request_type"])
        if kwargs["request_type"] == "mindagent_coordinator":
            yield {"type": "token", "content": '{"focus":"map_review","search":"","action":"answer"}'}
        else:
            assert TEACHING["map_review"].guidance in kwargs["messages"][0]["content"]
            yield {"type": "token", "content": "private answer"}

    monkeypatch.setattr(llm_service, "chat_stream", provider)
    monkeypatch.setattr(Timeline, "_save", AsyncMock())
    monkeypatch.setattr(runtime, "end_turn", AsyncMock(return_value=True))
    timeline = Timeline(_teacher(), 0)
    turn = runtime.Turn(
        runtime.TurnInput(message="private question", use_memory=False),
        Thread(diagram={"nodes": [{"id": "root", "text": "private node"}]}),
        [],
        initial_release(),
        timeline,
    )

    async def run():
        return [item async for item in turn.events()]

    assert asyncio.run(run())[-1] == runtime.frame({"event": "done"})
    assert calls == ["mindagent_coordinator", "mindagent_teaching"]
    assert timeline.events[1]["route"] == {
        "focus": "map_review",
        "action": "answer",
        "memory": False,
        "retrieval": False,
        "reason": "planner",
    }
    assert "private" not in json.dumps(timeline.events)


def test_router_rejects_unregistered_skills_and_keeps_search_private() -> None:
    """Untrusted model output cannot turn a search or arbitrary skill into telemetry."""
    request = runtime.TurnInput(message="private question")
    plan = runtime.parse_plan('{"search":"private","focus":"private"}', request.message)
    route = plan.route(request, {})
    assert route.reason == "fallback" and route.focus == "general"
    assert route.retrieval and route.memory
    assert "private" not in route.model_dump_json()
    for focus, skill in TEACHING.items():
        assert runtime.Plan(search="", focus=focus).route(request, {}).skill == skill


def test_cancel_discards_partial_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """Closing a stream releases the lease without saving partial model text."""

    async def answer(_turn):
        yield "partial"

    finish = AsyncMock(return_value=True)
    monkeypatch.setattr(runtime, "end_turn", finish)
    monkeypatch.setattr(runtime.Turn, "_answer", answer)
    monkeypatch.setattr(Timeline, "_save", AsyncMock())
    timeline = Timeline(_teacher(), 0)
    turn = runtime.Turn(runtime.TurnInput(message="sensitive"), Thread(), [], initial_release(), timeline)

    async def disconnect():
        stream = turn.events()
        assert await anext(stream) == "partial"
        await stream.aclose()

    asyncio.run(disconnect())
    finish.assert_awaited_once_with(turn.user, turn.thread, None, 0, None)
    assert timeline.status == "cancelled"
    assert "sensitive" not in json.dumps(timeline.events)
