"""Exercise the real MindMate SSE pipeline with no network, database or billable calls."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from models import AIAssistantRequest
from models.domain.auth import User
from routers.api import sse_streaming, training_center_chat
from routers.api.training_center_chat import LessonChatBody, lesson_chat_stream
from services.auth.thinking_coin.event_hub import ThinkingCoinMutation, empty_mutation
from services.dify.org_dify_inputs import DIAGRAM_INPUT_MAX
from services.dify.org_mindmate_client import MindmateDifyStream
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.transcript import Cue, Transcript
from services.infrastructure.http.error_handler import UserDailyTokenCapExceededError
from services.infrastructure.monitoring.mindmate_streaming import mindmate_streaming_snapshot
from services.mindmate import scoped_chat

_PRIVATE = "课程独有的字幕原文"
_CUES = (Cue(0, 0, 62000, "第一句话"), Cue(1, 62000, 90000, _PRIVATE))
_QUESTION = "请解释这句话。"
_REQUEST = Request({"type": "http", "headers": []})


async def _chunks(**_kwargs: Any) -> AsyncIterator[dict[str, Any]]:
    """A realistic Dify response with private fields repeated at several levels."""
    yield {"event": "workflow_started", "conversation_id": "thread", "data": {"inputs": _PRIVATE}}
    yield {"event": "agent_thought", "thought": _PRIVATE}
    yield {"event": "message", "answer": f"<think>{_PRIVATE}</think>"}
    yield {"event": "message", "answer": "初稿", "inputs": _PRIVATE}
    yield {"event": "message_replace", "answer": "答复", "conversation_id": "thread", "query": _PRIVATE}
    yield {
        "event": "message_end",
        "metadata": {
            "usage": {"prompt_tokens": 300, "completion_tokens": 10, "total_tokens": 310},
            "retriever_resources": [_PRIVATE],
        },
    }


class ChatDoubles:
    """Fake only external dependencies, leaving auth ordering and accounting calls observable."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.user = User(id=7, organization_id=3)
        self.transcript = AsyncMock(return_value=("课程标题", Transcript("revision", _CUES)))
        self.session_exit = AsyncMock(return_value=False)
        self.student = AsyncMock()
        self.history = AsyncMock(return_value="ci_mg_user_7")
        self.client = MagicMock(api_url="https://example.invalid")
        self.client.stream_chat.side_effect = _chunks
        self.target = AsyncMock(return_value=MindmateDifyStream(self.client, False, None, 2))
        self.budget = AsyncMock()
        self.coins = AsyncMock(return_value=False)
        self.settle = AsyncMock(return_value=empty_mutation())
        self.tokens = AsyncMock()
        self.activity = MagicMock()
        self.persona = AsyncMock()
        monkeypatch.setattr(training_center_chat, "lesson_transcript", self.transcript)
        monkeypatch.setattr(scoped_chat, "get_jwt_secret", lambda: "offline-test-key")
        monkeypatch.setattr(sse_streaming.org_cache, "get_by_id", AsyncMock(return_value=None))
        for name, stub in {
            "request_rls_session": MagicMock(return_value=MagicMock(__aexit__=self.session_exit)),
            "assert_student_ai_capability": self.student,
            "resolve_mindmate_stream_dify_user": self.history,
            "resolve_mindmate_dify_stream_short_lived": self.target,
            "apply_persona_inputs_for_organization_id": self.persona,
            "track_module_activity": AsyncMock(),
            "register_generation_session": AsyncMock(),
            "assert_llm_usage_budget": self.budget,
            "thinking_coins_apply_to_user": self.coins,
            "thinking_coin_post_llm_success_mutation": self.settle,
            "get_token_tracker": MagicMock(return_value=self.tokens),
            "schedule_user_usage_activity": self.activity,
        }.items():
            monkeypatch.setattr(sse_streaming, name, stub)

    async def turn(self, ref: str | None = None, *, lesson: str = "one", position: int = 63500) -> StreamingResponse:
        """Request one grounded response."""
        body = LessonChatBody(question=_QUESTION, position_ms=position, conversation_id=ref)
        return await lesson_chat_stream(_REQUEST, self.user, lesson, body, author=False)


@pytest.fixture(name="chat")
def _chat(monkeypatch: pytest.MonkeyPatch) -> ChatDoubles:
    """Isolate the stream from all infrastructure."""
    return ChatDoubles(monkeypatch)


async def _events(response: StreamingResponse) -> list[dict[str, Any]]:
    """Read all SSE data frames, ignoring keepalive comments."""
    events = []
    async for frame in response.body_iterator:
        assert isinstance(frame, str)
        if frame.startswith("data: "):
            events.append(json.loads(frame[6:]))
    return events


@pytest.mark.asyncio
async def test_grounding_is_private_and_usage_is_recorded(chat: ChatDoubles, caplog: pytest.LogCaptureFixture) -> None:
    """The context never becomes a question, debug preview, workflow event or global history item."""
    caplog.set_level(logging.DEBUG)
    response = await chat.turn()
    chat.session_exit.assert_awaited_once_with(None, None, None)
    chat.student.assert_awaited_once()
    chat.client.stream_chat.assert_not_called()
    chat.transcript.assert_awaited_once_with("one", author=False)
    assert response.headers["cache-control"] == "private, no-store"
    events = await _events(response)
    sent = chat.client.stream_chat.call_args.kwargs
    assert sent["message"] == _QUESTION
    assert sent["user_id"].startswith("ci_lesson_")
    assert sent["user_id"] == sent["inputs"]["mg_dify_user"]
    assert sent["auto_generate_name"] is False
    context = sent["inputs"]["mg_diagram"]
    assert all(value in context for value in ("课程标题", "63500 ms", "第一句话", "[01:02]", _PRIVATE, "Markdown"))
    assert _QUESTION not in context
    assert _PRIVATE not in str(events) + caplog.text + str(chat.activity.call_args)
    assert {"event": "message", "answer": "初稿"} in events
    assert {"event": "message_replace", "answer": "答复"} in events
    assert events[-1]["event"] == "message_end"
    assert events[-1]["conversation_id"] != "thread"
    chat.history.assert_not_called()
    assert chat.persona.await_args is not None and chat.target.await_args is not None
    assert chat.persona.await_args.args[1] == chat.target.await_args.args[0] == 3
    chat.budget.assert_awaited_once_with(7, 3, "mindmate", estimated_tokens=1, lang="zh")
    usage = chat.tokens.track_usage.await_args.kwargs
    assert (usage["user_id"], usage["organization_id"], usage["total_tokens"]) == (7, 3, 310)
    assert usage["request_type"] == "mindmate"
    assert chat.activity.call_args.kwargs["prompt_preview"] == _QUESTION
    assert chat.activity.call_args.kwargs["reply_preview"] is None
    chat.settle.assert_awaited_once_with(7, 3, "mindmate", None)


@pytest.mark.asyncio
async def test_continuation_is_bound_to_owner_lesson_revision_and_server(chat: ChatDoubles) -> None:
    """Every turn rechecks the source and only continues on the owning Dify server."""
    ref = (await _events(await chat.turn()))[-1]["conversation_id"]
    chat.target.return_value = MindmateDifyStream(chat.client, False, "thread", 2)
    await _events(await chat.turn(ref, position=2000))
    assert chat.target.await_args is not None
    assert chat.target.await_args.kwargs["conversation_server"] == 2
    sent = chat.client.stream_chat.call_args.kwargs
    assert sent["conversation_id"] == sent["inputs"]["mg_conversation_id"] == "thread"
    assert "2000 ms" in sent["inputs"]["mg_diagram"]
    chat.target.return_value = MindmateDifyStream(chat.client, False, None, 1)
    moved = (await _events(await chat.turn(ref)))[-1]["conversation_id"]
    assert moved != ref
    assert "mg_conversation_id" not in chat.client.stream_chat.call_args.kwargs["inputs"]
    for lesson, user, org, revision, token in (
        ("two", 7, 3, "revision", ref),
        ("one", 8, 3, "revision", ref),
        ("one", 7, 4, "revision", ref),
        ("one", 7, 3, "edited", ref),
        ("one", 7, 3, "revision", "thread"),
        ("one", 7, 3, "revision", "1" + ref[1:]),
    ):
        chat.user = User(id=user, organization_id=org)
        chat.transcript.return_value = ("课程标题", Transcript(revision, _CUES))
        with pytest.raises(HTTPException) as exc:
            await chat.turn(token, lesson=lesson)
        assert exc.value.status_code == 409
    assert chat.transcript.await_count == 9
    assert chat.target.await_count == 3
    chat.history.assert_not_called()


@pytest.mark.asyncio
async def test_thinking_coin_settlement(chat: ChatDoubles) -> None:
    """Coin users get one usage snapshot and footer, not a second token-buffer insert."""
    chat.coins.return_value = True
    chat.settle.return_value = ThinkingCoinMutation(True, 42, 0, 1, "mindmate")
    events = await _events(await chat.turn())
    assert chat.settle.await_args is not None
    snapshot = chat.settle.await_args.args[3]
    assert (snapshot.user_id, snapshot.organization_id, snapshot.total_tokens) == (7, 3, 310)
    assert snapshot.conversation_id == "thread"
    chat.tokens.track_usage.assert_not_awaited()
    assert [e["thinking_coins"]["balance"] for e in events if e["event"] == "thinking_coins"] == [42]


@pytest.mark.asyncio
async def test_visibility_capability_and_budget_block_upstream(chat: ChatDoubles) -> None:
    """Unavailable lessons, missing AI capability and over-budget accounts cannot start a turn."""
    chat.transcript.side_effect = TrainingCenterError("not_found")
    with pytest.raises(TrainingCenterError):
        await chat.turn()
    chat.transcript.side_effect = None
    chat.student.side_effect = HTTPException(403)
    with pytest.raises(HTTPException):
        await chat.turn()
    chat.student.side_effect = None
    chat.target.assert_not_called()
    chat.budget.side_effect = UserDailyTokenCapExceededError(100, 100)
    before = await mindmate_streaming_snapshot()
    events = await _events(await chat.turn())
    assert events[-1]["error_type"] == "daily_token_cap"
    assert await mindmate_streaming_snapshot() == before
    chat.client.stream_chat.assert_not_called()
    chat.settle.assert_not_called()


@pytest.mark.asyncio
async def test_stream_errors_are_private_and_not_charged(chat: ChatDoubles) -> None:
    """An upstream error may quote the inputs; a broken stream is not a successful turn."""

    async def upstream(**_kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        yield {"event": "error", "message": _PRIVATE}

    chat.client.stream_chat.side_effect = upstream
    events = await _events(await chat.turn())
    assert events[-1]["event"] == "error"
    assert _PRIVATE not in str(events)
    chat.settle.assert_not_called()
    chat.activity.assert_not_called()


@pytest.mark.asyncio
async def test_navigation_cancels_upstream(chat: ChatDoubles) -> None:
    """An aborted reader stops Dify and releases the live stream counter."""
    started = asyncio.Event()
    closed = asyncio.Event()

    async def upstream(**_kwargs: Any) -> AsyncIterator[dict[str, Any]]:
        try:
            started.set()
            await asyncio.Event().wait()
            yield {"event": "message_end"}
        finally:
            closed.set()

    chat.client.stream_chat.side_effect = upstream
    before = await mindmate_streaming_snapshot()
    task = asyncio.create_task(_events(await chat.turn()))
    await asyncio.wait_for(started.wait(), timeout=2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert closed.is_set()
    assert await mindmate_streaming_snapshot() == before
    chat.settle.assert_not_called()


@pytest.mark.asyncio
async def test_long_transcript_keeps_current_caption(chat: ChatDoubles) -> None:
    """The shared Start variable limit must not cut off the learner's current section."""
    cues = (Cue(0, 0, 62000, "字" * DIAGRAM_INPUT_MAX), _CUES[1])
    chat.transcript.return_value = ("标题", Transcript("long", cues))
    await _events(await chat.turn())
    context = chat.client.stream_chat.call_args.kwargs["inputs"]["mg_diagram"]
    assert _PRIVATE in context
    assert len(context) <= DIAGRAM_INPUT_MAX


@pytest.mark.asyncio
async def test_global_mindmate_keeps_its_identity_and_wire_format(chat: ChatDoubles) -> None:
    """The ordinary endpoint still emits Dify's native events and plain conversation ids."""
    turn = AIAssistantRequest.model_validate({"message": "hello", "user_id": "web"})
    events = await _events(await sse_streaming.ai_assistant_stream(turn, _REQUEST, "en", chat.user))
    chat.history.assert_awaited_once()
    assert chat.client.stream_chat.call_args.kwargs["user_id"] == "ci_mg_user_7"
    assert events[1]["event"] == "workflow_started"
    assert events[1]["conversation_id"] == "thread"
    assert events[-1]["metadata"]["usage"]["total_tokens"] == 310
    chat.transcript.assert_not_called()


def test_invalid_lesson_turn() -> None:
    """An empty question or caller-supplied context must not start a turn."""
    for fields in ({"question": "   "}, {"position_ms": -1}, {"inputs": {}}, {"user_id": "other"}):
        with pytest.raises(ValidationError):
            LessonChatBody.model_validate({"question": _QUESTION, "position_ms": 0, **fields})
