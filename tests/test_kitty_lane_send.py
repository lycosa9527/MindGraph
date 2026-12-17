"""Kitty pushes must skip a socket whose peer has already gone."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi import WebSocket
from fastapi.websockets import WebSocketState
from starlette.types import Message
from starlette.websockets import WebSocketDisconnect
from uvicorn.protocols.utils import ClientDisconnected

from services.kitty.context.messaging import safe_websocket_send
from services.kitty.infra.control.kitty_lane_send import send_kitty_ws_json
from services.kitty.session.runtime_state import voice_sessions


async def _receive() -> Message:
    """Unused. These sockets only send."""
    return {"type": "websocket.disconnect"}


def _connected_socket(exc: BaseException | None = None) -> tuple[WebSocket, list[dict[str, Any]]]:
    """A socket that still looks connected, then records a frame or fails the send."""
    sent: list[dict[str, Any]] = []

    async def send(message: Message) -> None:
        """Record the JSON body, or fail the way Starlette does for a gone peer."""
        if exc is not None:
            raise exc
        text = message.get("text")
        if not isinstance(text, str):
            return
        body = json.loads(text)
        if isinstance(body, dict):
            sent.append(body)

    socket = WebSocket({"type": "websocket"}, _receive, send)
    socket.client_state = WebSocketState.CONNECTED
    socket.application_state = WebSocketState.CONNECTED
    return socket, sent


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc",
    [WebSocketDisconnect(code=1006), ClientDisconnected()],
)
async def test_send_skips_gone_peer(exc: BaseException) -> None:
    """Focus and snapshot pushes stay successful when one Kitty socket is dead."""
    key = "lane-send-gone"
    socket, _sent = _connected_socket(exc)
    voice_sessions[key] = {
        "user_id": 8013,
        "diagram_session_id": "d1e3bb56",
        "_client_websocket": socket,
    }
    try:
        sent = await send_kitty_ws_json(8013, {"type": "snapshot"}, scope="d1e3bb56")
    finally:
        voice_sessions.pop(key, None)
    assert sent == 0


@pytest.mark.asyncio
async def test_send_delivers_to_a_live_socket() -> None:
    """A connected socket still receives the frame."""
    key = "lane-send-live"
    socket, frames = _connected_socket()
    voice_sessions[key] = {
        "user_id": 8013,
        "diagram_session_id": "d1e3bb56",
        "_client_websocket": socket,
    }
    try:
        sent = await send_kitty_ws_json(8013, {"type": "snapshot"}, scope="d1e3bb56")
    finally:
        voice_sessions.pop(key, None)
    assert sent == 1
    assert frames == [{"type": "snapshot"}]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc",
    [WebSocketDisconnect(code=1006), ClientDisconnected()],
)
async def test_safe_websocket_send_skips_gone_peer(exc: BaseException) -> None:
    """The mobile focus frame uses the same peer-gone rule as the snapshot push."""
    socket, _frames = _connected_socket(exc)
    sent = await safe_websocket_send(socket, {"type": "desktop_focus_update"})
    assert sent is False


@pytest.mark.asyncio
async def test_safe_websocket_send_reraises_unrelated_runtime_error() -> None:
    """A programming error on send is still a failure."""
    socket, _frames = _connected_socket(RuntimeError("serializer blew up"))
    with pytest.raises(RuntimeError, match="serializer blew up"):
        await safe_websocket_send(socket, {"type": "desktop_focus_update"})
