"""WorkBuddy canvas owner lookup and command ack."""

from __future__ import annotations

import asyncio

import pytest

from services.kitty.session.canvas_owner import find_canvas_owner_binding
from services.kitty.session.runtime_state import voice_sessions
from services.workbuddy.command_ack import (
    abandon_command,
    complete_command_ack,
    register_command,
    wait_for_command_ack,
)
from services.workbuddy.library import match_diagrams_by_title, normalize_diagram_type
from services.workbuddy.locks import command_blocked_during_practice
from services.workbuddy.payload import parse_tool_payload


def test_normalize_diagram_type_accepts_native_types() -> None:
    """WorkBuddy create accepts the ten native canvas types."""
    assert normalize_diagram_type("mindmap") == "mind_map"
    assert normalize_diagram_type("circle_map") == "circle_map"
    assert normalize_diagram_type("fishbone") is None


def test_match_diagrams_by_title_prefers_exact() -> None:
    """Spoken titles match exact first, then contains."""
    rows = [
        {"id": "1", "title": "春天"},
        {"id": "2", "title": "春天的花"},
    ]
    assert match_diagrams_by_title(rows, "春天") == [rows[0]]
    assert match_diagrams_by_title(rows, "花") == [rows[1]]


def test_find_canvas_owner_binding_returns_session() -> None:
    """Owner lookup returns the desktop session id and websocket."""
    voice_sessions.clear()
    sentinel = object()
    voice_sessions["voice_owner"] = {
        "user_id": 7,
        "diagram_session_id": "diag-1",
        "_kitty_canvas_owner": True,
        "_client_websocket": sentinel,
    }
    voice_sessions["voice_mobile"] = {
        "user_id": 7,
        "diagram_session_id": "diag-1",
        "_kitty_client_lane": "mobile",
        "_client_websocket": object(),
    }
    found = find_canvas_owner_binding(7, "diag-1")
    assert found is not None
    assert found[0] == "voice_owner"
    assert found[2] is sentinel
    voice_sessions.clear()


@pytest.mark.asyncio
async def test_canvas_command_ack_round_trip() -> None:
    """Owner ack completes the WorkBuddy waiter."""
    register_command("wb_test")
    complete_command_ack({"command_id": "wb_test", "ok": True})
    ack = await wait_for_command_ack("wb_test", timeout_sec=0.2)
    assert ack is not None
    assert ack["ok"] is True


@pytest.mark.asyncio
async def test_canvas_command_ack_timeout() -> None:
    """Missing owner ack times out."""
    register_command("wb_missing")
    ack = await wait_for_command_ack("wb_missing", timeout_sec=0.05)
    assert ack is None
    await asyncio.sleep(0)


def test_parse_tool_payload_rejects_non_object() -> None:
    """Canvas helpers treat invalid JSON as a structured error."""
    assert parse_tool_payload("not-json")["error"] == "invalid_json"
    assert parse_tool_payload("[1]")["ok"] is False
    assert parse_tool_payload('{"ok": true}')["ok"] is True


@pytest.mark.asyncio
async def test_abandon_command_drops_waiter() -> None:
    """Undelivered canvas commands do not leave a pending ack waiter."""
    register_command("wb_abandon")
    abandon_command("wb_abandon")
    ack = await wait_for_command_ack("wb_abandon", timeout_sec=0.05)
    assert ack is None


def test_structural_node_edits_block_during_practice() -> None:
    """Add/rename/delete wait until drag practice exits."""
    assert command_blocked_during_practice("add_node") is True
    assert command_blocked_during_practice("update_node") is True
    assert command_blocked_during_practice("delete_node") is True
    assert command_blocked_during_practice("save") is False
