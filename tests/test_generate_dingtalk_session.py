"""generate_dingtalk short RLS sessions around LLM/Playwright."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agents.core import prompt_to_diagram_run as p2d
from models.requests.requests_diagram import GenerateDingTalkRequest
from routers.api import png_export as mod
from services.diagram.dify_user_resolve import DiagramSaveIdentity
from services.infrastructure.http.error_handler import ThinkingCoinInsufficientError
from utils.chinese_language_policy import bind_simplified_chinese_policy, clear_simplified_chinese_policy


def _user() -> MagicMock:
    user = MagicMock()
    user.id = 7
    user.organization_id = 1
    user.name = "tester"
    return user


def _request() -> MagicMock:
    request = MagicMock()
    request.headers = {"Accept-Language": "zh"}
    request.state = MagicMock()
    request.state.request_id = "req-dt"
    request.state.api_key_id = None
    request.url = MagicMock()
    request.url.scheme = "https"
    request.url.netloc = "example.com"
    return request


@pytest.mark.asyncio
async def test_generate_dingtalk_closes_rls_before_llm_and_screenshot() -> None:
    """Identity session must exit before LLM + Playwright hold no open txn."""
    session_open = {"value": False}
    llm_saw_closed: list[bool] = []
    shot_saw_closed: list[bool] = []

    fake_db = MagicMock()
    fake_cm = MagicMock()

    async def _enter(_self: object) -> MagicMock:
        session_open["value"] = True
        return fake_db

    async def _exit(_self: object, *_args: object) -> bool:
        session_open["value"] = False
        return False

    fake_cm.__aenter__ = _enter
    fake_cm.__aexit__ = _exit

    async def _chat(**_kwargs: object) -> tuple[str, dict]:
        llm_saw_closed.append(not session_open["value"])
        return (
            '{"diagram_type":"mind_map","spec":{"topic":"T","children":[]}}',
            {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        )

    async def _shot(**_kwargs: object) -> bytes:
        shot_saw_closed.append(not session_open["value"])
        return b"PNG"

    identity = DiagramSaveIdentity(user_id=7, organization_id=1, dify_user_key="")
    req = GenerateDingTalkRequest.model_validate({"prompt": "draw a map", "language": "zh"})

    with (
        patch.object(mod, "actor_rls_session", return_value=fake_cm),
        patch.object(mod, "system_rls_session", return_value=fake_cm),
        patch.object(
            mod,
            "resolve_diagram_save_identity",
            new=AsyncMock(return_value=identity),
        ),
        patch.object(p2d, "get_prompt", return_value="User: {user_prompt}"),
        patch.object(p2d.llm_service, "chat_with_usage", new=AsyncMock(side_effect=_chat)),
        patch.object(mod, "capture_diagram_screenshot", new=AsyncMock(side_effect=_shot)),
        patch.object(mod, "try_save_diagram_to_library", new=AsyncMock(return_value=None)),
        patch.object(
            mod,
            "store_generation_preview_outcome",
            new=AsyncMock(return_value=True),
        ),
        patch.object(mod, "build_public_temp_image_url", return_value="https://x/t.png"),
        patch.object(mod, "generate_signed_url", return_value="/temp_images/x.png?sig=1"),
        patch.object(mod, "persist_dingtalk_temp_png", new=AsyncMock()),
        patch.object(mod, "schedule_module_activity"),
        patch.object(mod, "schedule_user_usage_activity"),
        patch.object(mod, "temp_images_signed_ttl", return_value=86400),
    ):
        response = await mod.generate_dingtalk_png(req, _request(), None, _user())

    assert response is not None
    assert getattr(response, "status_code", None) == 200
    assert llm_saw_closed == [True]
    assert shot_saw_closed == [True]
    assert session_open["value"] is False


@pytest.mark.asyncio
async def test_generate_dingtalk_replies_when_thinking_coins_run_out() -> None:
    """Dify must get a 200 body so DingTalk posts the balance message instead of failing the workflow."""
    fake_db = MagicMock()
    fake_cm = MagicMock()

    async def _enter(_self: object) -> MagicMock:
        return fake_db

    async def _exit(_self: object, *_args: object) -> bool:
        return False

    fake_cm.__aenter__ = _enter
    fake_cm.__aexit__ = _exit

    identity = DiagramSaveIdentity(user_id=7, organization_id=1, dify_user_key="mindbot_1_staff")
    req = GenerateDingTalkRequest.model_validate({"prompt": "画一张图", "language": "zh"})
    coin_error = ThinkingCoinInsufficientError(balance=8, cost=15, user_message="english fallback")

    with (
        patch.object(mod, "actor_rls_session", return_value=fake_cm),
        patch.object(mod, "system_rls_session", return_value=fake_cm),
        patch.object(
            mod,
            "resolve_diagram_save_identity",
            new=AsyncMock(return_value=identity),
        ),
        patch.object(mod, "run_prompt_to_diagram_llm", new=AsyncMock(side_effect=coin_error)),
        patch.object(mod, "schedule_module_activity"),
    ):
        response = await mod.generate_dingtalk_png(req, _request(), None, _user())

    assert response.status_code == 200
    body = bytes(response.body).decode()
    assert "思维币不足" in body
    assert "8" in body
    assert "15" in body


@pytest.mark.asyncio
async def test_generate_dingtalk_api_key_applies_overseas_policy() -> None:
    """Dify calls with an API key, so the saved diagram must follow the resolved account."""
    fake_cm = MagicMock()
    fake_cm.__aenter__ = AsyncMock(return_value=MagicMock())
    fake_cm.__aexit__ = AsyncMock(return_value=False)
    overseas = SimpleNamespace(id=7, name="o", allows_simplified_chinese=False)

    async def _bind(_user_id: object) -> None:
        bind_simplified_chinese_policy(overseas)

    chat = AsyncMock(return_value=('{"diagram_type":"mind_map","spec":{"topic":"长城","children":[]}}', {}))
    save = AsyncMock(return_value=None)
    identity = DiagramSaveIdentity(user_id=7, organization_id=1, dify_user_key="mg_user_7")
    req = GenerateDingTalkRequest.model_validate({"prompt": "长城", "language": "Simplified Chinese"})
    try:
        with (
            patch.object(mod, "system_rls_session", return_value=fake_cm),
            patch.object(mod, "resolve_diagram_save_identity", new=AsyncMock(return_value=identity)),
            patch.object(mod, "bind_simplified_chinese_policy_for_user_id", new=AsyncMock(side_effect=_bind)),
            patch.object(p2d, "get_prompt", return_value="User: {user_prompt}"),
            patch.object(p2d.llm_service, "chat_with_usage", new=chat),
            patch.object(mod, "capture_diagram_screenshot", new=AsyncMock(return_value=b"PNG")),
            patch.object(mod, "try_save_diagram_to_library", new=save),
            patch.object(mod, "store_generation_preview_outcome", new=AsyncMock(return_value=True)),
            patch.object(mod, "build_public_temp_image_url", return_value="https://x/t.png"),
            patch.object(mod, "generate_signed_url", return_value="/temp_images/x.png?sig=1"),
            patch.object(mod, "persist_dingtalk_temp_png", new=AsyncMock()),
            patch.object(mod, "schedule_module_activity"),
            patch.object(mod, "schedule_user_usage_activity"),
            patch.object(mod, "temp_images_signed_ttl", return_value=86400),
        ):
            await mod.generate_dingtalk_png(req, _request(), None, None)
    finally:
        clear_simplified_chinese_policy()

    assert save.await_args is not None
    kwargs = save.await_args.kwargs
    assert kwargs["language"] == "zh-hant"
    assert kwargs["title"] == "長城"
    assert kwargs["spec"]["topic"] == "長城"


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ("zh", "zh"),
        ("Traditional Chinese", "zh-hant"),
        ("Simplified Chinese", "zh"),
        ("French ", "fr"),
        ("", "zh"),
    ],
)
def test_dingtalk_language_accepts_dify_names(sent: str, expected: str) -> None:
    """The chatflow HTTP node forwards mg_output_language_name, which may be blank."""
    req = GenerateDingTalkRequest.model_validate({"prompt": "画一张图", "language": sent})
    assert req.language == expected


def test_dingtalk_language_rejects_unknown_value() -> None:
    """Values that are neither a registry code nor an English name still fail validation."""
    with pytest.raises(ValueError):
        GenerateDingTalkRequest.model_validate({"prompt": "画一张图", "language": "Klingon"})
