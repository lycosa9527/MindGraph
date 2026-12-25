"""WorkBuddy live canvas when the owner WebSocket is on another worker."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.kitty.infra.control.kitty_control_fanout import parse_kitty_control_envelope
from services.kitty.session.runtime_state import voice_sessions
from services.workbuddy.canvas import apply_canvas_command, require_owner
from services.workbuddy.command_ack import (
    complete_command_ack,
    configure_command_ack_relay,
    persist_command_ack,
    register_command,
    reset_command_ack_relay_for_tests,
    wait_for_command_ack,
)
from services.workbuddy.command_ack_relay import (
    handle_command_ack_relay,
    publish_command_ack_relay,
)
from services.workbuddy.owner import wait_for_canvas_owner
from services.workbuddy.payload import parse_tool_payload
from tests.typing_helpers import mock_await_args


@pytest.fixture(autouse=True)
def _isolate_workbuddy_owner_state() -> Any:
    """Keep process-local Kitty sessions and ack relay isolated between tests."""
    voice_sessions.clear()
    reset_command_ack_relay_for_tests()
    yield
    voice_sessions.clear()
    reset_command_ack_relay_for_tests()


@pytest.mark.asyncio
async def test_wait_for_canvas_owner_uses_redis_lease_on_other_worker() -> None:
    """MCP worker treats Redis presence as a live owner instead of no_owner."""
    live = {
        "diagram_type": "double_bubble_map",
        "diagram_data": {"nodes": [{"id": "n1", "text": "茶叶"}]},
        "diagram_display_title": "茶叶 vs 咖啡",
    }
    with (
        patch(
            "services.workbuddy.owner.canvas_owner_available",
            AsyncMock(return_value=True),
        ),
        patch(
            "services.workbuddy.owner.load_kitty_live_context",
            AsyncMock(return_value=live),
        ),
    ):
        binding = await wait_for_canvas_owner(3, "diag-tea", timeout_sec=0.2)

    assert binding is not None
    assert binding.is_remote is True
    assert binding.websocket is None
    assert binding.diagram_type == "double_bubble_map"
    assert binding.session_context["diagram_display_title"] == "茶叶 vs 咖啡"


@pytest.mark.asyncio
async def test_require_owner_succeeds_when_owner_is_elsewhere() -> None:
    """require_owner no longer fails closed solely because the WS is remote."""
    with (
        patch(
            "services.workbuddy.owner.canvas_owner_available",
            AsyncMock(return_value=True),
        ),
        patch(
            "services.workbuddy.owner.load_kitty_live_context",
            AsyncMock(return_value={"diagram_type": "mind_map"}),
        ),
    ):
        binding, error = await require_owner(3, "diag-tea")

    assert error == ""
    assert binding is not None
    assert binding.websocket is None


@pytest.mark.asyncio
async def test_remote_canvas_command_publishes_sse_and_waits_for_ack() -> None:
    """Owner on another worker still receives workbuddy_canvas_command via SSE."""
    remote = MagicMock(
        is_remote=True,
        websocket=None,
        scope="diag-tea",
        session_context={"diagram_type": "mind_map"},
        diagram_type="mind_map",
        voice_session_id="workbuddy-remote:3:diag-tea",
        session={"context": {"diagram_type": "mind_map"}, "diagram_type": "mind_map"},
    )

    async def _publish(_user_id: int, _scope: str, outbound: dict[str, Any]) -> bool:
        params = outbound.get("params")
        command_id = params.get("command_id") if isinstance(params, dict) else ""
        complete_command_ack({"command_id": command_id, "ok": True, "result": {"nodes": []}})
        return True

    with (
        patch(
            "services.workbuddy.canvas.require_owner",
            AsyncMock(return_value=(remote, "")),
        ),
        patch(
            "services.workbuddy.canvas.publish_kitty_canvas_action",
            AsyncMock(side_effect=_publish),
        ) as sse,
        patch(
            "services.workbuddy.canvas.live_diagram_snapshot",
            AsyncMock(return_value={"nodes": []}),
        ),
    ):
        raw = await apply_canvas_command(3, "diag-tea", "read_live")

    parsed = parse_tool_payload(raw)
    assert parsed["ok"] is True
    sse.assert_awaited_once()
    outbound = mock_await_args(sse)[2]
    assert outbound["action"] == "workbuddy_canvas_command"
    assert outbound["params"]["command"] == "read_live"


@pytest.mark.asyncio
async def test_remote_add_node_uses_canvas_command() -> None:
    """Cross-worker add_node goes to the owner tab as one canvas command."""
    remote = MagicMock(
        is_remote=True,
        websocket=None,
        scope="diag-tea",
        session_context={"diagram_type": "mind_map"},
        diagram_type="mind_map",
        voice_session_id="workbuddy-remote:3:diag-tea",
        session={"context": {"diagram_type": "mind_map"}, "diagram_type": "mind_map"},
    )

    async def _publish(_user_id: int, _scope: str, outbound: dict[str, Any]) -> bool:
        params = outbound.get("params")
        command_id = params.get("command_id") if isinstance(params, dict) else ""
        complete_command_ack({"command_id": command_id, "ok": True, "result": {"node_id": "n2"}})
        return True

    with (
        patch(
            "services.workbuddy.canvas.require_owner",
            AsyncMock(return_value=(remote, "")),
        ),
        patch(
            "services.workbuddy.canvas.publish_kitty_canvas_action",
            AsyncMock(side_effect=_publish),
        ) as sse,
        patch(
            "services.workbuddy.canvas.live_diagram_snapshot",
            AsyncMock(return_value={"nodes": []}),
        ),
    ):
        raw = await apply_canvas_command(
            3,
            "diag-tea",
            "add_node",
            {"text": "茶多酚", "node": "茶叶"},
        )

    parsed = parse_tool_payload(raw)
    assert parsed["ok"] is True
    sse.assert_awaited_once()
    outbound = mock_await_args(sse)[2]
    assert outbound["params"]["command"] == "add_node"
    assert outbound["params"]["text"] == "茶多酚"
    assert outbound["params"]["node"] == "茶叶"


@pytest.mark.asyncio
async def test_canvas_command_prefers_owner_snapshot() -> None:
    """Mutation replies keep the owner tab snapshot with node ids and roles."""
    remote = MagicMock(
        is_remote=True,
        websocket=None,
        scope="diag-tea",
        session_context={"diagram_type": "tree_map"},
        diagram_type="tree_map",
        voice_session_id="workbuddy-remote:3:diag-tea",
        session={"context": {"diagram_type": "tree_map"}, "diagram_type": "tree_map"},
    )
    owner_snapshot = {
        "diagram_type": "tree_map",
        "node_ids": ["tree-topic", "leaf-1"],
        "nodes": [
            {"id": "tree-topic", "text": "水果", "role": "topic"},
            {"id": "leaf-1", "text": "草莓", "role": "leaf", "parent_id": "cat-1"},
        ],
    }

    async def _publish(_user_id: int, _scope: str, outbound: dict[str, Any]) -> bool:
        params = outbound.get("params")
        command_id = params.get("command_id") if isinstance(params, dict) else ""
        complete_command_ack(
            {
                "command_id": command_id,
                "ok": True,
                "result": {"node_id": "leaf-1"},
                "snapshot": owner_snapshot,
            }
        )
        return True

    with (
        patch(
            "services.workbuddy.canvas.require_owner",
            AsyncMock(return_value=(remote, "")),
        ),
        patch(
            "services.workbuddy.canvas.publish_kitty_canvas_action",
            AsyncMock(side_effect=_publish),
        ),
        patch(
            "services.workbuddy.canvas.live_diagram_snapshot",
            AsyncMock(return_value={"nodes": [{"id": "hub-only"}]}),
        ) as hub,
    ):
        raw = await apply_canvas_command(
            3,
            "diag-tea",
            "update_node",
            {"node_id": "leaf-1", "new_text": "草莓"},
        )

    parsed = parse_tool_payload(raw)
    assert parsed["ok"] is True
    assert parsed["snapshot"]["node_ids"] == ["tree-topic", "leaf-1"]
    assert parsed["snapshot"]["nodes"][1]["role"] == "leaf"
    hub.assert_not_awaited()


@pytest.mark.asyncio
async def test_canvas_command_ack_relays_across_workers() -> None:
    """Owner WS worker relays canvas_command_ack to the MCP waiter."""
    published: list[dict[str, Any]] = []

    async def _publish(payload: dict[str, Any]) -> bool:
        published.append(payload)
        return True

    configure_command_ack_relay(publish=_publish)
    register_command("wb_cross")
    waiter = asyncio.create_task(wait_for_command_ack("wb_cross", timeout_sec=0.4))
    await asyncio.sleep(0)

    matched_elsewhere = complete_command_ack({"command_id": "wb_other", "ok": True})
    assert matched_elsewhere is False
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert published
    assert published[0]["command_id"] == "wb_other"

    envelope = {
        "v": 1,
        "action": "canvas_command_ack",
        "scope": "canvas_command_ack",
        "user_id": 0,
        "reason": "canvas_command_ack",
        "ack": {"command_id": "wb_cross", "ok": True},
    }
    with patch(
        "services.workbuddy.command_ack_relay._auth_ok",
        return_value=True,
    ):
        handled = await handle_command_ack_relay(envelope)
    assert handled is True
    ack = await waiter
    assert ack is not None
    assert ack["ok"] is True


def test_parse_control_envelope_accepts_canvas_command_ack() -> None:
    """Kitty control parser treats canvas_command_ack as a relay action."""
    raw = json.dumps(
        {
            "v": 1,
            "action": "canvas_command_ack",
            "scope": "canvas_command_ack",
            "user_id": 0,
            "reason": "canvas_command_ack",
            "ack": {"command_id": "wb_x", "ok": True},
        }
    )
    parsed = parse_kitty_control_envelope(raw)
    assert parsed is not None
    assert parsed["_parsed_action"] == "canvas_command_ack"


@pytest.mark.asyncio
async def test_publish_command_ack_relay_requires_command_id() -> None:
    """Relay publish refuses an ack without command_id."""
    assert await publish_command_ack_relay({"ok": True}) is False


@pytest.mark.asyncio
async def test_wait_for_command_ack_reads_redis_mailbox() -> None:
    """MCP waiter completes from Redis when the in-process future never fires."""
    store: dict[str, str] = {}

    class _Redis:
        async def set(self, key: str, value: str, ex: int = 0) -> bool:
            """Store a fake Redis value."""
            del ex
            store[key] = value
            return True

        async def get(self, key: str) -> str | None:
            """Read a fake Redis value."""
            return store.get(key)

    register_command("wb_redis")
    with patch("services.workbuddy.command_ack.get_async_redis", return_value=_Redis()):
        await persist_command_ack({"command_id": "wb_redis", "ok": True})
        ack = await wait_for_command_ack("wb_redis", timeout_sec=0.3)
    assert ack is not None
    assert ack["ok"] is True
