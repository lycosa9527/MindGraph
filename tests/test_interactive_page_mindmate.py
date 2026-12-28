"""Exercise real AgentScope tool selection with only the paid providers replaced."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from models.requests.requests_interactive_pages import InteractivePageHtmlRequest
from routers.api import interactive_page_mindmate, interactive_pages
from services.features.interactive_page_mindmate import PageConsultation
from utils.auth import get_current_user

_PAGE = "<html><body>Activity</body></html>"
_REQUEST = {
    "title": "两小儿辩日",
    "outline": "小儿甲：近大远小。小儿乙：近热远凉。",
    "instruction": "请设计一堂课",
    "language": "zh",
    "has_diagram": True,
    "skill": "private skill",
    "previous": "<html><body>private draft</body></html>",
}
_STREAM = "/teaching-workspace/page/stream"
_READS = {
    "tool_calls": [
        {"id": name, "function": {"name": name, "arguments": "{}"}}
        for name in ("read_prompt", "read_diagram", "read_skill")
    ]
}


def _consult(focus: str) -> dict:
    return {
        "tool_calls": [
            {"id": "ask", "function": {"name": "consult_mindmate", "arguments": json.dumps({"focus": focus})}}
        ]
    }


def _reply(*events: dict) -> StreamingResponse:
    async def frames():
        yield ": keepalive\n\n"
        for event in events:
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(frames())


@pytest.fixture(name="studio")
def fixture_studio(monkeypatch: pytest.MonkeyPatch):
    """The real page routes, with a teacher identity and no live database or model."""
    monkeypatch.setenv("MINDMATE_DIFY_USER_PREFIX", "dev_test")
    app = FastAPI()
    app.include_router(interactive_pages.router, prefix="/teaching-workspace")
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=19, organization_id=2)
    chat = AsyncMock()
    stream = AsyncMock()
    monkeypatch.setattr(interactive_pages, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(interactive_pages, "_prepare_connectors", AsyncMock(return_value=[]))
    monkeypatch.setattr(interactive_pages.llm_service, "chat_raw", chat)
    monkeypatch.setattr(interactive_page_mindmate, "mindmate_stream_response", stream)
    return TestClient(app), chat, stream


@pytest.mark.parametrize(
    "focus",
    ["diagram_explain", "diagram_review", "diagram_activity", "misconception", "variation", "lesson", "thinking"],
)
def test_advice_routing(studio, focus: str) -> None:
    """Only diagram-specific questions enter the graph's mg_diagram branch."""
    client, chat, stream = studio
    stream.return_value = _reply(
        {"event": "message", "answer": "discarded"},
        {"event": "message_replace", "answer": "Ask about "},
        {"event": "message", "answer": "distance"},
        {"event": "message_end", "conversation_id": "private-reference"},
    )
    chat.side_effect = [_READS, _consult(focus), {"content": "invalid"}, _READS, {"content": _PAGE}]
    response = client.post(_STREAM, json=_REQUEST)
    assert '"event": "page"' in response.text, response.text
    assert '"name": "consult_mindmate"' in response.text
    assert "Ask about" not in response.text and "private-reference" not in response.text
    stream.assert_awaited_once()
    turn, _, user = stream.await_args.args
    assert user.id == 19 and turn.user_id == stream.await_args.kwargs["scope"].dify_user_id
    assert turn.language == "zh" and not turn.auto_generate_name and not turn.conversation_id
    assert "private" not in turn.message
    if focus.startswith("diagram_"):
        assert turn.inputs == {"mg_diagram": _REQUEST["outline"]}
    else:
        assert turn.inputs == {} and _REQUEST["outline"] in turn.message
    messages = chat.await_args_list[2].kwargs["messages"]
    result = next(row["content"] for row in messages if row.get("tool_call_id") == "ask")
    assert result == "Ask about distance"
    retry = chat.await_args.kwargs["messages"]
    prompt = next(row["content"] for row in retry if row.get("tool_call_id") == "read_prompt")
    assert json.loads(prompt)["mindmate_advice"] == result


def test_style_change_needs_no_consultation(studio) -> None:
    """The builder can skip the available tool for a purely visual edit."""
    client, chat, stream = studio
    chat.side_effect = [_READS, {"content": _PAGE}]
    response = client.post(_STREAM, json={**_REQUEST, "instruction": "改为蓝色"})
    assert '"event": "page"' in response.text
    tools = chat.await_args.kwargs["tools"]
    assert any(tool["function"]["name"] == "consult_mindmate" for tool in tools)
    stream.assert_not_awaited()


def test_automatic_consultation(studio) -> None:
    """A mixed request can consult MindMate without a diagram, mode or explicit mention."""
    client, chat, stream = studio
    chat.side_effect = [_READS, _consult("variation"), {"content": _PAGE}]
    stream.return_value = _reply({"event": "message", "answer": "vary one condition"}, {"event": "message_end"})
    request = {**_REQUEST, "has_diagram": False, "instruction": "设计变式练习，做成拖拽网页"}
    response = client.post(_STREAM, json=request)
    assert '"name": "consult_mindmate"' in response.text
    assert '"event": "page"' in response.text
    stream.assert_awaited_once()
    turn = stream.await_args.args[0]
    assert turn.inputs == {} and request["instruction"] in turn.message


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        ("internal_error", "page"),
        ("daily_token_cap", "daily_token_cap"),
        ("thinking_coin_insufficient", "thinking_coin_insufficient"),
    ],
)
def test_consultation_failure(studio, error: str, expected: str) -> None:
    """Optional consultation can fail open for outages, never for a budget refusal."""
    client, chat, stream = studio
    chat.side_effect = [_READS, _consult("lesson"), {"content": _PAGE}]
    stream.return_value = _reply({"event": "error", "error_type": error, "message": "private"})
    response = client.post(_STREAM, json=_REQUEST)
    assert "private" not in response.text
    if expected == "page":
        assert '"name": "mindmate_unavailable"' in response.text
        assert '"event": "page"' in response.text
    else:
        assert f'"error_type": "{expected}"' in response.text
        assert '"event": "page"' not in response.text
        assert chat.await_count == 2


@pytest.mark.asyncio
async def test_bounded_calls() -> None:
    """Parallel calls share one answer and cannot turn topic-only text into a diagram."""
    ask = AsyncMock(return_value="Advice")
    page = InteractivePageHtmlRequest.model_validate({**_REQUEST, "has_diagram": False})
    advice = PageConsultation(page, ask)
    await advice.consult("diagram_review")
    ask.assert_not_awaited()
    await asyncio.gather(advice.consult("thinking"), advice.consult("lesson"))
    ask.assert_awaited_once()
