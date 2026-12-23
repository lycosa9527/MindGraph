"""Pending WorkBuddy canvas-command acks from the owning desktop tab.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Optional

logger = logging.getLogger(__name__)

_PENDING: dict[str, asyncio.Future[dict[str, Any]]] = {}


def new_command_id() -> str:
    """Mint a canvas-command id."""
    return f"wb_{uuid.uuid4().hex[:16]}"


def register_command(command_id: str) -> asyncio.Future[dict[str, Any]]:
    """Register a waiter for the owning canvas ack."""
    loop = asyncio.get_running_loop()
    future: asyncio.Future[dict[str, Any]] = loop.create_future()
    _PENDING[command_id] = future
    return future


def complete_command_ack(message: dict[str, Any]) -> bool:
    """Complete a pending canvas command from the owner tab."""
    raw = message.get("command_id")
    command_id = raw.strip() if isinstance(raw, str) else ""
    if not command_id:
        logger.warning("[WorkBuddy] canvas ack missing command_id")
        return False
    future = _PENDING.get(command_id)
    if future is None or future.done():
        logger.warning("[WorkBuddy] orphan canvas ack command_id=%s", command_id)
        return False
    future.set_result(dict(message))
    return True


def abandon_command(command_id: str) -> None:
    """Drop a waiter when the owner tab never received the command."""
    future = _PENDING.pop(command_id, None)
    if future is not None and not future.done():
        future.cancel()


async def wait_for_command_ack(
    command_id: str,
    *,
    timeout_sec: float = 20.0,
) -> Optional[dict[str, Any]]:
    """Wait for the owner ack, or None on timeout."""
    future = _PENDING.get(command_id)
    if future is None:
        logger.warning("[WorkBuddy] ack waiter missing command_id=%s", command_id)
        return None
    try:
        result = await asyncio.wait_for(asyncio.shield(future), timeout=timeout_sec)
        _PENDING.pop(command_id, None)
        return result
    except TimeoutError:
        logger.warning(
            "[WorkBuddy] canvas ack timeout command_id=%s timeout_sec=%s",
            command_id,
            timeout_sec,
        )
        _PENDING.pop(command_id, None)
        if not future.done():
            future.cancel()
        return None
