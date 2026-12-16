"""
WebSocket inbound limits (frame size, per-connection message rate).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import os
import time
from collections import deque
from collections.abc import Mapping
from typing import Any, Optional

from starlette.requests import ClientDisconnect
from starlette.websockets import WebSocket, WebSocketDisconnect
from uvicorn.protocols.utils import ClientDisconnected
from websockets.exceptions import ConnectionClosed, ConnectionClosedError, ConnectionClosedOK

from services.utils.error_types import BACKGROUND_INFRA_ERRORS

# Peer already left. Newer Starlette wraps ``ClientDisconnected`` as
# ``WebSocketDisconnect``; older Starlette lets ``ClientDisconnected`` out.
WS_CLIENT_GONE_ERRORS: tuple[type[BaseException], ...] = (
    RuntimeError,
    ConnectionError,
    OSError,
    WebSocketDisconnect,
    ConnectionClosed,
    ConnectionClosedError,
    ConnectionClosedOK,
    ClientDisconnect,
    ClientDisconnected,
)

# Best-effort pushes. A gone socket is a missed frame, not a failed HTTP request.
WS_PUSH_SEND_ERRORS: tuple[type[BaseException], ...] = (
    *WS_CLIENT_GONE_ERRORS,
    *BACKGROUND_INFRA_ERRORS,
)


def _optional_positive_int(name: str) -> int:
    """Optional positive int."""
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return 0
    try:
        parsed = int(raw)
    except ValueError:
        return 0
    return parsed if parsed > 0 else 0


# Max UTF-8 byte length for a single inbound text frame (non-collab endpoints).
DEFAULT_MAX_WS_TEXT_BYTES = 256 * 1024

# Collab full-spec updates may reach ~768 KiB JSON; cap inbound at 1 MiB UTF-8.
WORKSHOP_WS_BYTES_ENV = _optional_positive_int("COLLAB_WS_MAX_TEXT_BYTES")
if WORKSHOP_WS_BYTES_ENV:
    WORKSHOP_MAX_WS_TEXT_BYTES = min(max(WORKSHOP_WS_BYTES_ENV, 65536), 2 * 1024 * 1024)
else:
    WORKSHOP_MAX_WS_TEXT_BYTES = 1024 * 1024

# Maximum dict/list nesting for inbound collab JSON (DoS guard).
COLLAB_JSON_DEPTH_ENV = _optional_positive_int("COLLAB_WS_MAX_JSON_DEPTH")
if COLLAB_JSON_DEPTH_ENV:
    MAX_COLLAB_INBOUND_JSON_DEPTH = max(8, min(COLLAB_JSON_DEPTH_ENV, 128))
else:
    MAX_COLLAB_INBOUND_JSON_DEPTH = 48

# Sliding window: max JSON control/data messages per second per connection.
DEFAULT_MAX_WS_MESSAGES_PER_SECOND = 40


def text_payload_from_websocket_receive(message: Mapping[str, object]) -> str:
    """
    Decode user payload from an ASGI ``websocket.receive`` event.

    Text frames expose ``text``; binary frames expose ``bytes``. Starlette's
    ``receive_text()`` raises KeyError if the client sends a binary frame.
    """
    val = message.get("text")
    if val is not None:
        return str(val)
    raw = message.get("bytes")
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw).decode("utf-8", errors="replace")
    if isinstance(raw, memoryview):
        return raw.tobytes().decode("utf-8", errors="replace")
    if raw is not None:
        return str(raw)
    return ""


async def safe_websocket_send_text(websocket: WebSocket, text: str) -> None:
    """Send a text frame; ignore failures when the client has already gone away."""
    try:
        await websocket.send_text(text)
    except WS_CLIENT_GONE_ERRORS:
        pass


async def close_websocket_quietly(websocket: WebSocket, code: int = 1000, reason: str = "") -> None:
    """Close the socket. A peer that has already left is ignored."""
    try:
        if reason:
            await websocket.close(code=code, reason=reason)
        else:
            await websocket.close(code=code)
    except WS_CLIENT_GONE_ERRORS:
        pass


async def receive_websocket_text_frame(websocket: WebSocket) -> str:
    """Next client data frame as UTF-8 text, or raise WebSocketDisconnect."""
    message = await websocket.receive()
    if message["type"] == "websocket.disconnect":
        raw_code = message.get("code", 1000)
        if raw_code is None:
            code = 1000
        else:
            try:
                code = int(raw_code)
            except (TypeError, ValueError):
                code = 1000
        raise WebSocketDisconnect(code, message.get("reason"))
    return text_payload_from_websocket_receive(message)


def inbound_text_exceeds_limit(text: str, max_bytes: int) -> bool:
    """Return True if *text* encodes to more than *max_bytes* UTF-8 bytes."""
    return len(text.encode("utf-8")) > max_bytes


def json_value_nesting_depth(value: Any, current: int = 0) -> int:
    """Return maximum nested dict/list depth (0 for scalars)."""
    if isinstance(value, dict):
        if not value:
            return current + 1
        return max(json_value_nesting_depth(item, current + 1) for item in value.values())
    if isinstance(value, list):
        if not value:
            return current + 1
        return max(json_value_nesting_depth(item, current + 1) for item in value)
    return current


def collab_json_exceeds_depth(value: Any, max_depth: int) -> bool:
    """True if *value* nests deeper than *max_depth*."""
    return json_value_nesting_depth(value) > max_depth


def kitty_ws_max_json_depth() -> int:
    """Kitty ws max json depth."""
    raw = _optional_positive_int("KITTY_WS_MAX_JSON_DEPTH")
    if raw:
        return max(8, min(raw, 64))
    return 32


def kitty_ws_idle_timeout_seconds() -> Optional[float]:
    """
    Close Kitty / voice WebSocket when no inbound client message is received for this long.

    Returns:
        Positive seconds (clamped), or None when idle shutdown is disabled
        (``KITTY_WS_IDLE_TIMEOUT_SECONDS=0`` or similar).
    """
    raw = os.environ.get("KITTY_WS_IDLE_TIMEOUT_SECONDS", "300").strip().lower()
    if raw in ("", "0", "off", "false", "none", "disable", "disabled"):
        return None
    try:
        sec = int(raw, 10)
    except ValueError:
        return 300.0
    sec = max(30, min(sec, 86400))
    return float(sec)


async def receive_websocket_json_object_bounded(
    websocket: WebSocket,
    max_utf8_bytes: int,
    max_nesting_depth: int,
):
    """
    Read one text (or binary UTF-8) frame, enforce UTF-8 byte and JSON nesting limits.

    Returns:
        Parsed dict from JSON object root.

    Raises:
        WebSocketDisconnect: Client disconnected.
        ValueError: Frame too large, not a JSON object, too deeply nested, or invalid JSON.
    """
    message = await websocket.receive()
    if message["type"] == "websocket.disconnect":
        raw_code = message.get("code", 1000)
        if raw_code is None:
            code = 1000
        else:
            try:
                code = int(raw_code)
            except (TypeError, ValueError):
                code = 1000
        raise WebSocketDisconnect(code, message.get("reason"))
    text = text_payload_from_websocket_receive(message)
    if inbound_text_exceeds_limit(text, max_utf8_bytes):
        raise ValueError("websocket_json_frame_too_large")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("websocket_json_invalid") from exc
    if not isinstance(data, dict):
        raise ValueError("websocket_json_not_object")
    if collab_json_exceeds_depth(data, max_nesting_depth):
        raise ValueError("websocket_json_too_deep")
    return data


class WebsocketMessageRateLimiter:
    """Sliding 1-second window limiter for WebSocket message frequency."""

    def __init__(self, max_messages_per_second: int) -> None:
        """init  ."""
        self._max = max_messages_per_second
        self._timestamps: deque[float] = deque()

    def allow(self) -> bool:
        """Return True if another message is allowed in the current window."""
        now = time.monotonic()
        while self._timestamps and now - self._timestamps[0] > 1.0:
            self._timestamps.popleft()
        if len(self._timestamps) >= self._max:
            return False
        self._timestamps.append(now)
        return True
