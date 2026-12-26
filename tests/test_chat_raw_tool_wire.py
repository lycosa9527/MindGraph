"""Canvas chat_raw clients must forward tools and keep provider tool_calls."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from services.llm.llm_health import LLMHealthChecker
from services.llm.llm_load_balancer_helper import LLMLoadBalancerHelper
from services.llm.openai_chat_wire import chat_raw_result
from services.infrastructure.utils.client_manager import ClientManager
from services.infrastructure.utils.llm_routing_store import clear_overrides_for_tests, replace_overrides
from clients.llm.dashscope import DeepSeekClient, KimiClient
from clients.llm.volcengine import VolcengineClient

_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_prompt",
            "description": "Read the teacher prompt.",
            "parameters": {"type": "object", "properties": {}},
        },
    }
]
_MESSAGES = [{"role": "user", "content": "先调用 read_prompt。"}]
_TOOL_CALL = {
    "id": "call_1",
    "type": "function",
    "function": {"name": "read_prompt", "arguments": "{}"},
}


class _JsonResponse:
    """httpx stand-in that returns one chat completion body."""

    status_code = 200

    def __init__(self, body: dict[str, Any]) -> None:
        self._body = body

    def json(self) -> dict[str, Any]:
        """Return the recorded provider payload."""
        return self._body


class _CaptureClient:
    """httpx stand-in that keeps the JSON body and returns tool_calls."""

    def __init__(self, captured: dict[str, Any], body: dict[str, Any]) -> None:
        self._captured = captured
        self._body = body

    async def post(self, *_args: object, **kwargs: object) -> _JsonResponse:
        """Record the JSON body of the completion POST."""
        posted = kwargs["json"]
        assert isinstance(posted, dict)
        self._captured["json"] = posted
        return _JsonResponse(self._body)


class _CaptureManager:
    """Returns the capturing client."""

    def __init__(self, captured: dict[str, Any], body: dict[str, Any]) -> None:
        self._captured = captured
        self._body = body

    async def get_client(self, *_args: object) -> _CaptureClient:
        """Return the client that captures the request body."""
        return _CaptureClient(self._captured, self._body)


def _tool_body() -> dict[str, Any]:
    """DashScope tool-call turn with a null content field."""
    return {
        "choices": [{"message": {"content": None, "tool_calls": [_TOOL_CALL]}}],
        "usage": {"total_tokens": 12},
    }


def test_chat_raw_result_keeps_null_content_tool_calls() -> None:
    """A tool-call turn is not dropped when the provider sends content: null."""
    result = chat_raw_result({"content": None, "tool_calls": [_TOOL_CALL]}, {"total_tokens": 3})
    assert result["content"] == ""
    assert result["tool_calls"] == [_TOOL_CALL]
    assert result["usage"] == {"total_tokens": 3}


@pytest.fixture(name="dashscope_payload", autouse=True)
def fixture_dashscope_payload(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Install the offline transport and its dummy key before clients read cached config."""
    captured: dict[str, Any] = {}
    monkeypatch.setattr("clients.llm.dashscope.config.__class__.QWEN_API_KEY", property(lambda _self: "test"))
    monkeypatch.setattr("clients.llm.dashscope.get_httpx_manager", lambda: _CaptureManager(captured, _tool_body()))
    return captured


@pytest.fixture(name="canvas_clients")
def fixture_canvas_clients(monkeypatch: pytest.MonkeyPatch) -> ClientManager:
    """Register platform aliases without constructing any external SDK clients."""
    monkeypatch.setattr(
        "services.infrastructure.utils.client_manager.VolcengineClient",
        lambda alias: SimpleNamespace(model_alias=alias),
    )
    monkeypatch.setattr("services.infrastructure.utils.client_manager.OmniClient", object)
    manager = ClientManager()
    manager.initialize()
    return manager


@pytest.mark.asyncio
async def test_glm_without_balancing(canvas_clients: ClientManager) -> None:
    """GLM stays on Ark and only the unbalanced DashScope Kimi is a separate health target."""
    model, _ = await LLMLoadBalancerHelper.apply_load_balancing("glm", False, None)
    assert canvas_clients.get_client(model) is canvas_clients.get_client("ark-kimi")
    assert canvas_clients.get_client(model) is not canvas_clients.get_client("kimi")
    service = SimpleNamespace(client_manager=canvas_clients, load_balancer=None)
    health = LLMHealthChecker(service)
    assert {"glm", "kimi"}.issubset(health.get_available_models())
    assert "ark-kimi" not in health.get_available_models()
    service.load_balancer = SimpleNamespace(enabled=True)
    assert "glm" in health.get_available_models()
    assert "kimi" not in health.get_available_models()


@pytest.mark.asyncio
@pytest.mark.parametrize(("alias", "setting"), [("qwen3.8-flash", "QWEN_FLASH_MODEL"), ("qwen3-max", "QWEN_MAX_MODEL")])
async def test_qwen_tool_turn_uses_live_model(
    dashscope_payload: dict[str, Any], canvas_clients: ClientManager, alias: str, setting: str
) -> None:
    """An override made after startup must match the next request, including tool-only turns."""
    client = canvas_clients.get_client(alias)
    replace_overrides({setting: "qwen-live"})
    try:
        result = await client.chat_completion(_MESSAGES, tools=_TOOLS, tool_choice="auto")
        assert dashscope_payload["json"]["model"] == "qwen-live"
        assert dashscope_payload["json"]["tools"] == _TOOLS
        assert result["content"] == ""
        assert result["tool_calls"] == [_TOOL_CALL]
        await client.chat_completion(_MESSAGES, dashscope_model="qwen-one-off")
        assert dashscope_payload["json"]["model"] == "qwen-one-off"
    finally:
        clear_overrides_for_tests()


@pytest.mark.asyncio
async def test_express_forwards_tools_and_returns_tool_calls(dashscope_payload: dict[str, Any]) -> None:
    """Express must send the page-agent tools and surface the provider tool_calls."""
    result = await DeepSeekClient(model_id="express").async_chat_completion(
        _MESSAGES,
        tools=_TOOLS,
        tool_choice="auto",
        enable_thinking=False,
    )
    body = dashscope_payload["json"]
    assert isinstance(body, dict)
    assert body["tools"] == _TOOLS
    assert body["tool_choice"] == "auto"
    assert result["content"] == ""
    assert result["tool_calls"] == [_TOOL_CALL]


@pytest.mark.asyncio
async def test_dashscope_kimi_accepts_tool_kwargs(dashscope_payload: dict[str, Any]) -> None:
    """DashScope Kimi must accept chat_raw tool kwargs instead of raising TypeError."""
    result = await KimiClient().async_chat_completion(
        _MESSAGES,
        tools=_TOOLS,
        tool_choice="auto",
        enable_thinking=False,
    )
    body = dashscope_payload["json"]
    assert isinstance(body, dict)
    assert body["tools"] == _TOOLS
    assert result["tool_calls"] == [_TOOL_CALL]


@pytest.mark.asyncio
async def test_volcengine_forwards_tools_and_returns_tool_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """Kimi, Doubao and the Volcengine DeepSeek leg share this completion path."""
    captured: dict[str, Any] = {}
    message = SimpleNamespace(
        content=None,
        tool_calls=[
            SimpleNamespace(
                id="call_1",
                type="function",
                function=SimpleNamespace(name="read_prompt", arguments="{}"),
            )
        ],
    )
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=SimpleNamespace(prompt_tokens=4, completion_tokens=8, total_tokens=12),
    )

    async def _create(**kwargs: Any) -> SimpleNamespace:
        captured.update(kwargs)
        return completion

    monkeypatch.setattr(
        "clients.llm.volcengine.config.__class__.ARK_API_KEY",
        property(lambda _self: "test"),
    )
    monkeypatch.setattr(
        "clients.llm.volcengine.VolcengineClient._get_endpoint_id",
        lambda _self, _alias: "ep-test",
    )
    client = VolcengineClient("ark-doubao21")
    monkeypatch.setattr(client.client.chat.completions, "create", AsyncMock(side_effect=_create))

    result = await client.async_chat_completion(
        _MESSAGES,
        tools=_TOOLS,
        tool_choice="auto",
        enable_thinking=False,
    )
    assert captured["tools"] == _TOOLS
    assert captured["tool_choice"] == "auto"
    assert result["content"] == ""
    assert result["tool_calls"][0]["function"]["name"] == "read_prompt"
