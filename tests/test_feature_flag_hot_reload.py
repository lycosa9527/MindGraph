"""
Regression tests for admin feature hot on/off.

Covers feature_flag_gate prefixes, workshop WS await on org-access, env reload
fan-out origin skip, and MindMate seminar staying outside the flag map.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from starlette.requests import Request

from routers.features.markets.router import alipay_notify
from services.infrastructure.http.feature_gate import feature_flag_gate
from services.infrastructure.sync.env_reload_fanout import handle_env_reload_message
from utils.auth.roles import (
    FEATURE_KEY_TO_CONFIG_ATTR,
    FEATURE_KEYS_SCHOOL_ADMIN_GRANT_GATED,
    FEATURE_KEYS_WITH_ORG_ACCESS,
)


def _request(path: str, method: str = "GET") -> Request:
    """Build a minimal ASGI request for the feature gate."""
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }
    return Request(scope)


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_seminar_without_a_flag():
    """MindMate seminar is a regular service and is not behind a feature flag."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    response = await feature_flag_gate(_request("/api/mindmate/seminar/start"), call_next)
    call_next.assert_awaited_once()
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_feature_flag_gate_blocks_markets_when_disabled():
    """Hot-off markets via gate without per-route Depends."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_MARKETS=False, FEATURE_THINKING_COINS=False),
    ):
        response = await feature_flag_gate(_request("/api/markets/listings"), call_next)
    assert response.status_code == 404
    call_next.assert_not_awaited()


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_markets_when_enabled():
    """Markets requests pass through when FEATURE_MARKETS is on."""
    downstream = MagicMock(status_code=200)
    call_next = AsyncMock(return_value=downstream)
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_MARKETS=True, FEATURE_THINKING_COINS=False),
    ):
        response = await feature_flag_gate(_request("/api/markets/listings"), call_next)
    assert response is downstream
    call_next.assert_awaited_once()


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_markets_when_thinking_coins_enabled():
    """Thinking-coin Alipay packs keep /api/markets up without FEATURE_MARKETS."""
    downstream = MagicMock(status_code=200)
    call_next = AsyncMock(return_value=downstream)
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_MARKETS=False, FEATURE_THINKING_COINS=True),
    ):
        response = await feature_flag_gate(_request("/api/markets/orders"), call_next)
    assert response is downstream
    call_next.assert_awaited_once()


@pytest.mark.asyncio
async def test_alipay_notify_stays_open_for_thinking_coins():
    """Coin-pack payments can confirm when the Markets catalog flag is off."""
    request = _request("/api/markets/payments/alipay/notify", method="POST")
    with patch(
        "routers.features.markets.helpers.config",
        SimpleNamespace(FEATURE_MARKETS=False, FEATURE_THINKING_COINS=False),
    ):
        closed = await alipay_notify(request, None, MagicMock())
    assert closed.status_code == 200
    assert closed.body == b"fail"

    with (
        patch(
            "routers.features.markets.helpers.config",
            SimpleNamespace(FEATURE_MARKETS=False, FEATURE_THINKING_COINS=True),
        ),
        patch("routers.features.markets.router.load_alipay_config", return_value=None),
    ):
        opened = await alipay_notify(request, None, MagicMock())
    assert opened.status_code == 503


@pytest.mark.asyncio
async def test_feature_flag_gate_blocks_workshop_ws_prefix():
    """Workshop chat WebSocket HTTP upgrade path is gated."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_WORKSHOP_CHAT=False),
    ):
        response = await feature_flag_gate(_request("/api/ws/workshop-chat"), call_next)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_packed_roles_when_workshop_on():
    """研习社 can load Course Builder mascots when FEATURE_TRAINING is off."""
    downstream = MagicMock(status_code=200)
    call_next = AsyncMock(return_value=downstream)
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_TRAINING=False, FEATURE_WORKSHOP_CHAT=True),
    ):
        response = await feature_flag_gate(
            _request("/api/training/assets/roles/11-clap.webp"),
            call_next,
        )
    assert response is downstream
    call_next.assert_awaited_once()


@pytest.mark.asyncio
async def test_feature_flag_gate_blocks_packed_roles_when_both_off():
    """Packed mascots stay hidden when training and 研习社 are both off."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_TRAINING=False, FEATURE_WORKSHOP_CHAT=False),
    ):
        response = await feature_flag_gate(
            _request("/api/training/assets/roles/11-clap.webp"),
            call_next,
        )
    assert response.status_code == 404
    call_next.assert_not_awaited()


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_audio_fetch_when_knowledge_space_off():
    """DashScope audio fetch stays up when File Center is off."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_KNOWLEDGE_SPACE=False),
    ):
        blocked = await feature_flag_gate(_request("/api/knowledge-space/packages"), call_next)
        allowed = await feature_flag_gate(
            _request("/api/knowledge-space/audio-fetch/token"),
            call_next,
        )
    assert blocked.status_code == 404
    assert allowed.status_code == 200
    call_next.assert_awaited_once()


@pytest.mark.asyncio
async def test_feature_flag_gate_does_not_block_kitty_prefix():
    """Kitty Agent is a core module and is not behind a feature-flag gate."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    response = await feature_flag_gate(_request("/api/kitty/session/x"), call_next)
    assert response.status_code == 200
    call_next.assert_awaited()


@pytest.mark.asyncio
async def test_feature_flag_gate_library_prefix_does_not_block_learning_sheets():
    """My-library learning sheets are not the FEATURE_LIBRARY document catalog."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_LIBRARY=False),
    ):
        blocked = await feature_flag_gate(_request("/api/library/documents"), call_next)
        allowed = await feature_flag_gate(_request("/api/my-library/learning-sheets"), call_next)
        clips = await feature_flag_gate(_request("/api/my-library/clips"), call_next)
    assert blocked.status_code == 404
    assert allowed.status_code == 200
    assert clips.status_code == 200
    assert call_next.await_count == 2


@pytest.mark.asyncio
async def test_feature_flag_gate_blocks_mcp_when_disabled():
    """MCP Streamable HTTP is gated when FEATURE_MCP_HTTP is off."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_MCP_HTTP=False),
    ):
        response = await feature_flag_gate(_request("/api/mcp"), call_next)
    assert response.status_code == 404
    call_next.assert_not_awaited()


@pytest.mark.asyncio
async def test_feature_flag_gate_blocks_word_addin_download_when_disabled():
    """Word add-in zip is gated when FEATURE_WORD_ADDIN is off."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_WORD_ADDIN=False),
    ):
        response = await feature_flag_gate(
            _request("/api/downloads/mindgraph-word-addin"),
            call_next,
        )
    assert response.status_code == 404
    call_next.assert_not_awaited()


@pytest.mark.asyncio
async def test_feature_flag_gate_blocks_wechat_when_disabled():
    """WeChat QR routes are gated by FEATURE_WECHAT_LOGIN."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_WECHAT_LOGIN=False, FEATURE_DINGTALK_LOGIN=True),
    ):
        response = await feature_flag_gate(
            _request("/api/auth/oauth/wechat/start"),
            call_next,
        )
    assert response.status_code == 404
    call_next.assert_not_awaited()


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_dingtalk_when_oauth_on():
    """DingTalk stays available when OAuth is on and WeChat is off."""
    downstream = MagicMock(status_code=200)
    call_next = AsyncMock(return_value=downstream)
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_WECHAT_LOGIN=False, FEATURE_DINGTALK_LOGIN=True),
    ):
        response = await feature_flag_gate(
            _request("/api/auth/oauth/dingtalk/start"),
            call_next,
        )
    assert response is downstream
    call_next.assert_awaited_once()


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_oauth_shared_when_wechat_only():
    """/providers stays up when only WeChat is on."""
    downstream = MagicMock(status_code=200)
    call_next = AsyncMock(return_value=downstream)
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_WECHAT_LOGIN=True, FEATURE_DINGTALK_LOGIN=False),
    ):
        response = await feature_flag_gate(
            _request("/api/auth/oauth/providers"),
            call_next,
        )
    assert response is downstream
    call_next.assert_awaited_once()


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_word_addin_download_when_enabled():
    """Word add-in zip passes through when FEATURE_WORD_ADDIN is on."""
    downstream = MagicMock(status_code=200)
    call_next = AsyncMock(return_value=downstream)
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_WORD_ADDIN=True),
    ):
        response = await feature_flag_gate(
            _request("/api/downloads/mindgraph-word-addin"),
            call_next,
        )
    assert response is downstream
    call_next.assert_awaited_once()


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_mcp_when_enabled():
    """MCP requests pass through when FEATURE_MCP_HTTP is on."""
    downstream = MagicMock(status_code=200)
    call_next = AsyncMock(return_value=downstream)
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_MCP_HTTP=True),
    ):
        response = await feature_flag_gate(_request("/api/mcp/"), call_next)
    assert response is downstream
    call_next.assert_awaited_once()


def test_mindmate_seminar_is_not_a_feature_flag():
    """Seminar is always on, so it has no env key and no org-grant row."""
    assert "feature_mindmate_seminar" not in FEATURE_KEY_TO_CONFIG_ATTR
    assert "feature_mindmate_seminar" not in FEATURE_KEYS_WITH_ORG_ACCESS


def test_concept_map_flag_maps_to_config_attr():
    """Concept maps stay behind FEATURE_CONCEPT_MAP."""
    assert FEATURE_KEY_TO_CONFIG_ATTR["feature_concept_map"] == "FEATURE_CONCEPT_MAP"


def test_mindagent_flag_maps_to_config_attr():
    """MindAgent stays behind FEATURE_MINDAGENT."""
    assert FEATURE_KEY_TO_CONFIG_ATTR["feature_mindagent"] == "FEATURE_MINDAGENT"


def test_teaching_workspace_flag_maps_to_config_attr():
    """AI工作坊 stays behind FEATURE_TEACHING_WORKSPACE."""
    assert FEATURE_KEY_TO_CONFIG_ATTR["feature_teaching_workspace"] == "FEATURE_TEACHING_WORKSPACE"


@pytest.mark.asyncio
async def test_feature_flag_gate_blocks_mindagent_when_disabled():
    """MindAgent API is gated when FEATURE_MINDAGENT is off."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_MINDAGENT=False),
    ):
        response = await feature_flag_gate(_request("/api/mindagent/threads"), call_next)
    assert response.status_code == 404
    call_next.assert_not_awaited()


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_mindagent_when_enabled():
    """MindAgent requests pass through when FEATURE_MINDAGENT is on."""
    downstream = MagicMock(status_code=200)
    call_next = AsyncMock(return_value=downstream)
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_MINDAGENT=True),
    ):
        response = await feature_flag_gate(_request("/api/mindagent/threads"), call_next)
    assert response is downstream
    call_next.assert_awaited_once()


@pytest.mark.asyncio
async def test_feature_flag_gate_blocks_teaching_workspace_when_disabled():
    """AI工作坊 API is gated when FEATURE_TEACHING_WORKSPACE is off."""
    call_next = AsyncMock(return_value=MagicMock(status_code=200))
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_TEACHING_WORKSPACE=False),
    ):
        response = await feature_flag_gate(_request("/api/teaching-workspace/tasks"), call_next)
    assert response.status_code == 404
    call_next.assert_not_awaited()


@pytest.mark.asyncio
async def test_feature_flag_gate_allows_teaching_workspace_when_enabled():
    """AI工作坊 requests pass through when FEATURE_TEACHING_WORKSPACE is on."""
    downstream = MagicMock(status_code=200)
    call_next = AsyncMock(return_value=downstream)
    with patch(
        "services.infrastructure.http.feature_gate.config",
        SimpleNamespace(FEATURE_TEACHING_WORKSPACE=True),
    ):
        response = await feature_flag_gate(_request("/api/teaching-workspace/tasks"), call_next)
    assert response is downstream
    call_next.assert_awaited_once()


def test_workshop_chat_is_grant_gated_to_preview_orgs():
    """School admins do not auto-pass Workshop Chat; preview orgs gate the module."""
    assert FEATURE_KEY_TO_CONFIG_ATTR["feature_workshop_chat"] == "FEATURE_WORKSHOP_CHAT"
    assert "feature_workshop_chat" in FEATURE_KEYS_WITH_ORG_ACCESS
    assert "feature_workshop_chat" in FEATURE_KEYS_SCHOOL_ADMIN_GRANT_GATED


def test_workshop_ws_awaits_can_access_workshop_chat():
    """Source must await the async org-access helper (not treat the coroutine as truthy)."""
    source = Path("routers/features/workshop_chat/ws.py").read_text(encoding="utf-8")
    assert "await can_access_workshop_chat(user)" in source
    assert "if not can_access_workshop_chat(user):" not in source


@pytest.mark.asyncio
async def test_env_reload_fanout_skips_same_origin():
    """Publisher worker must not reload twice from its own fan-out message."""
    with patch("services.infrastructure.sync.env_reload_fanout.reload_runtime_config_from_dotenv") as reload_mock:
        await handle_env_reload_message(
            '{"v":1,"origin":"worker-a"}',
            "worker-a",
        )
        reload_mock.assert_not_called()


@pytest.mark.asyncio
async def test_env_reload_fanout_applies_for_other_origin():
    """Sibling workers reload when they receive another origin's message."""
    with patch("services.infrastructure.sync.env_reload_fanout.reload_runtime_config_from_dotenv") as reload_mock:
        await handle_env_reload_message(
            '{"v":1,"origin":"worker-a"}',
            "worker-b",
        )
        reload_mock.assert_called_once()
