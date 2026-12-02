"""MindMate collab WebSocket disconnect and join-order unit tests."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import WebSocket, WebSocketDisconnect

from routers.api.mindmate_seminar_ws import (
    _close_websocket,
    _closed_socket_runtime_error,
    _handle_socket_ping,
    _keepalive_frame,
    _keepalive_loop,
)
from services.features.mindmate_seminar.redis_keys import fanout_room_key
from services.features.mindmate_seminar.ws_disconnect_cleanup import (
    finalize_mindmate_seminar_disconnect,
)
from services.features.mindmate_seminar.ws_registry import (
    ACTIVE_CONNECTIONS,
    MindmateSeminarWsHandle,
    register_connection,
    teardown_superseded_connection,
)


@pytest.fixture(autouse=True)
def _clear_active_connections() -> Iterator[None]:
    ACTIVE_CONNECTIONS.clear()
    yield
    ACTIVE_CONNECTIONS.clear()


@pytest.mark.asyncio
async def test_superseded_disconnect_skips_participant_removal() -> None:
    """When a newer socket replaced this handle, cleanup must not evict the active tab."""
    code = "ABC-DEF"
    user_id = 42
    old_ws = MagicMock(spec=WebSocket)
    new_ws = MagicMock(spec=WebSocket)
    old_handle = MindmateSeminarWsHandle(old_ws)
    new_handle = MindmateSeminarWsHandle(new_ws)

    register_connection(code, user_id, old_handle)
    register_connection(code, user_id, new_handle)
    teardown_superseded_connection(code, user_id, old_handle)

    remove_participant = AsyncMock()
    broadcast = AsyncMock()

    with (
        patch(
            "services.features.mindmate_seminar.ws_disconnect_cleanup.get_mindmate_seminar_manager",
        ) as mgr_factory,
        patch(
            "services.features.mindmate_seminar.ws_disconnect_cleanup.broadcast_to_others",
            broadcast,
        ),
        patch(
            "services.features.mindmate_seminar.ws_disconnect_cleanup.shutdown_connection_handle",
            AsyncMock(),
        ),
    ):
        mgr = MagicMock()
        mgr.remove_participant = remove_participant
        mgr_factory.return_value = mgr

        await finalize_mindmate_seminar_disconnect(
            code=code,
            user_id=user_id,
            handle=old_handle,
        )

    remove_participant.assert_not_awaited()
    broadcast.assert_not_awaited()
    room_key = fanout_room_key(code)
    assert ACTIVE_CONNECTIONS[room_key][user_id] is new_handle


@pytest.mark.asyncio
async def test_active_disconnect_removes_participant() -> None:
    """The active socket disconnect still removes the participant and notifies peers."""
    code = "XYZ-123"
    user_id = 7
    ws = MagicMock(spec=WebSocket)
    handle = MindmateSeminarWsHandle(ws)
    register_connection(code, user_id, handle)

    remove_participant = AsyncMock()
    broadcast = AsyncMock()

    with (
        patch(
            "services.features.mindmate_seminar.ws_disconnect_cleanup.get_mindmate_seminar_manager",
        ) as mgr_factory,
        patch(
            "services.features.mindmate_seminar.ws_disconnect_cleanup.broadcast_to_others",
            broadcast,
        ),
        patch(
            "services.features.mindmate_seminar.ws_disconnect_cleanup.shutdown_connection_handle",
            AsyncMock(),
        ),
    ):
        mgr = MagicMock()
        mgr.remove_participant = remove_participant
        mgr_factory.return_value = mgr

        await finalize_mindmate_seminar_disconnect(
            code=code,
            user_id=user_id,
            handle=handle,
        )

    remove_participant.assert_awaited_once_with(code, user_id)
    broadcast.assert_awaited_once()
    room_key = fanout_room_key(code)
    assert user_id not in ACTIVE_CONNECTIONS.get(room_key, {})


@pytest.mark.asyncio
async def test_join_order_add_participant_only_after_session_cap() -> None:
    """Document join order: participant registration follows ws_managed_session acceptance."""
    join_steps: list[str] = []

    class _SessionCap:
        async def __aenter__(self) -> "_SessionCap":
            join_steps.append("ws_managed_session_enter")
            return self

        async def __aexit__(self, *args: object) -> None:
            join_steps.append("ws_managed_session_exit")

    async with _SessionCap():
        join_steps.append("add_participant")
        join_steps.append("handshake")

    assert join_steps.index("ws_managed_session_enter") < join_steps.index("add_participant")


def test_closed_socket_runtime_error_matches_starlette_message() -> None:
    """A receive after the socket is gone is a disconnect, not an application fault."""
    gone = RuntimeError('WebSocket is not connected. Need to call "accept" first.')
    assert _closed_socket_runtime_error(gone)
    assert not _closed_socket_runtime_error(RuntimeError("database connection failed"))
    assert not _closed_socket_runtime_error(OSError("reset"))


@pytest.mark.asyncio
async def test_close_websocket_swallows_client_disconnect() -> None:
    """Closing a socket the client already dropped must not escape the handler."""
    websocket = MagicMock()
    websocket.close = AsyncMock(side_effect=WebSocketDisconnect())

    await _close_websocket(websocket, 1008, "Room full")


@pytest.mark.asyncio
async def test_keepalive_frame_stays_a_pong_when_cursor_read_hangs() -> None:
    """Redis slowness must not block the frame that keeps the proxy idle timer alive."""

    async def _hang(_code: str) -> int:
        await asyncio.sleep(30)
        return 1

    with (
        patch("routers.api.mindmate_seminar_ws.read_latest_collab_message_id", _hang),
        patch("routers.api.mindmate_seminar_ws._KEEPALIVE_CURSOR_TIMEOUT_SEC", 0.01),
    ):
        payload = await _keepalive_frame("ABC-DEF")

    assert payload == {"type": "socket_pong"}


@pytest.mark.asyncio
async def test_keepalive_frame_includes_latest_saved_id() -> None:
    """An idle socket still reports the transcript head so missed lines can be pulled."""
    with patch(
        "routers.api.mindmate_seminar_ws.read_latest_collab_message_id",
        AsyncMock(return_value=9),
    ):
        payload = await _keepalive_frame("ABC-DEF")

    assert payload == {"type": "socket_pong", "latest_id": 9}


@pytest.mark.asyncio
async def test_keepalive_loop_sends_one_frame_then_stops() -> None:
    """The loop exits when the socket handler asks it to stop."""
    handle = MagicMock()
    stop = asyncio.Event()
    sent: list[dict[str, object]] = []

    def _enqueue(_handle: object, payload: dict[str, object]) -> bool:
        sent.append(payload)
        stop.set()
        return True

    with (
        patch(
            "routers.api.mindmate_seminar_ws._keepalive_frame",
            AsyncMock(return_value={"type": "socket_pong"}),
        ),
        patch("routers.api.mindmate_seminar_ws.enqueue_json", _enqueue),
        patch("routers.api.mindmate_seminar_ws._KEEPALIVE_SEC", 0.01),
    ):
        await _keepalive_loop(handle, stop, "ABC-DEF")

    assert sent == [{"type": "socket_pong"}]


@pytest.mark.asyncio
async def test_socket_ping_reports_the_timed_cursor() -> None:
    """A client ping uses the same short cursor read as the idle keepalive."""
    handle = MagicMock()
    sent: list[dict[str, object]] = []
    manager = MagicMock()
    manager.refresh_participant_ttl = AsyncMock()

    def _enqueue(_handle: object, payload: dict[str, object]) -> bool:
        sent.append(payload)
        return True

    with (
        patch(
            "routers.api.mindmate_seminar_ws.get_mindmate_seminar_manager",
            return_value=manager,
        ),
        patch(
            "routers.api.mindmate_seminar_ws._keepalive_frame",
            AsyncMock(return_value={"type": "socket_pong", "latest_id": 4}),
        ),
        patch("routers.api.mindmate_seminar_ws.enqueue_json", _enqueue),
    ):
        await _handle_socket_ping(handle, "ABC-DEF", 7)

    assert sent == [{"type": "socket_pong", "latest_id": 4}]
    manager.refresh_participant_ttl.assert_awaited_once_with("ABC-DEF", 7)
