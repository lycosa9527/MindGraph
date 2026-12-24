"""Pending WorkBuddy canvas-command acks from the owning desktop tab.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any, Awaitable, Callable, Optional

from redis.exceptions import RedisError

from services.kitty.infra.redis.kitty_redis_keys import workbuddy_canvas_ack_key
from services.redis.redis_async_client import get_async_redis

logger = logging.getLogger(__name__)

_PENDING: dict[str, asyncio.Future[dict[str, Any]]] = {}
_ACK_TTL_SEC = 200
_ACK_POLL_SEC = 0.05
CommandAckPublishFn = Callable[[dict[str, Any]], Awaitable[bool]]
_COMMAND_ACK_PUBLISH_SLOT: list[CommandAckPublishFn] = []


def configure_command_ack_relay(*, publish: CommandAckPublishFn) -> None:
    """Register Redis publish used when a local pending canvas ack is missing."""
    _COMMAND_ACK_PUBLISH_SLOT.clear()
    _COMMAND_ACK_PUBLISH_SLOT.append(publish)


def reset_command_ack_relay_for_tests() -> None:
    """Drop the relay publisher so unit tests stay process-local."""
    _COMMAND_ACK_PUBLISH_SLOT.clear()


def _schedule_command_ack_relay(message: dict[str, Any]) -> bool:
    """Publish an orphan canvas ack so the waiting worker can complete it."""
    if not _COMMAND_ACK_PUBLISH_SLOT:
        return False
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return False
    publish_fn = _COMMAND_ACK_PUBLISH_SLOT[0]

    async def _relay() -> None:
        await publish_fn(dict(message))

    try:
        loop.create_task(_relay())
    except RuntimeError:
        logger.debug("[WorkBuddy] canvas ack relay skipped: no running loop")
        return False
    return True


def new_command_id() -> str:
    """Mint a canvas-command id."""
    return f"wb_{uuid.uuid4().hex[:16]}"


def register_command(command_id: str) -> asyncio.Future[dict[str, Any]]:
    """Register a waiter for the owning canvas ack."""
    loop = asyncio.get_running_loop()
    future: asyncio.Future[dict[str, Any]] = loop.create_future()
    _PENDING[command_id] = future
    return future


async def persist_command_ack(message: dict[str, Any]) -> None:
    """Store a canvas-command ack so the waiting worker can read it from Redis."""
    raw = message.get("command_id")
    command_id = raw.strip() if isinstance(raw, str) else ""
    if not command_id:
        return
    redis = get_async_redis()
    if redis is None:
        return
    try:
        await redis.set(
            workbuddy_canvas_ack_key(command_id),
            json.dumps(dict(message), ensure_ascii=False),
            ex=_ACK_TTL_SEC,
        )
    except (RedisError, TypeError, ValueError) as exc:
        logger.debug("[WorkBuddy] canvas ack persist failed command_id=%s: %s", command_id, exc)


async def load_command_ack(command_id: str) -> Optional[dict[str, Any]]:
    """Read a persisted canvas-command ack, if the owner tab already finished."""
    cleaned = (command_id or "").strip()
    if not cleaned:
        return None
    redis = get_async_redis()
    if redis is None:
        return None
    try:
        raw = await redis.get(workbuddy_canvas_ack_key(cleaned))
    except RedisError as exc:
        logger.debug("[WorkBuddy] canvas ack load failed command_id=%s: %s", cleaned, exc)
        return None
    if not raw:
        return None
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    try:
        data = json.loads(text)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _schedule_persist_command_ack(message: dict[str, Any]) -> None:
    """Persist an inbound ack without blocking the Kitty WebSocket handler."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    async def _persist() -> None:
        await persist_command_ack(message)

    try:
        loop.create_task(_persist())
    except RuntimeError:
        logger.debug("[WorkBuddy] canvas ack persist skipped: no running loop")


def complete_command_ack(message: dict[str, Any], *, allow_relay: bool = True) -> bool:
    """Complete a pending canvas command from the owner tab.

    When the waiter lives on another Uvicorn worker, optionally publish a Redis
    relay so that worker can finish the canvas-command wait.
    """
    raw = message.get("command_id")
    command_id = raw.strip() if isinstance(raw, str) else ""
    if not command_id:
        logger.warning("[WorkBuddy] canvas ack missing command_id")
        return False
    future = _PENDING.get(command_id)
    if future is None or future.done():
        _schedule_persist_command_ack(message)
        if allow_relay and _schedule_command_ack_relay(message):
            return False
        logger.warning("[WorkBuddy] orphan canvas ack command_id=%s", command_id)
        return False
    _schedule_persist_command_ack(message)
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
    deadline = asyncio.get_running_loop().time() + timeout_sec
    try:
        while True:
            if future.done():
                result = future.result()
                _PENDING.pop(command_id, None)
                return result
            stored = await load_command_ack(command_id)
            if stored is not None:
                if not future.done():
                    future.set_result(stored)
                _PENDING.pop(command_id, None)
                return stored
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                break
            try:
                result = await asyncio.wait_for(
                    asyncio.shield(future),
                    timeout=min(_ACK_POLL_SEC, remaining),
                )
                _PENDING.pop(command_id, None)
                return result
            except TimeoutError:
                continue
        logger.warning(
            "[WorkBuddy] canvas ack timeout command_id=%s timeout_sec=%s",
            command_id,
            timeout_sec,
        )
        _PENDING.pop(command_id, None)
        if not future.done():
            future.cancel()
        return None
    except asyncio.CancelledError:
        _PENDING.pop(command_id, None)
        raise
