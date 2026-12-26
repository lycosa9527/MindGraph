"""Resolve and wait for the WorkBuddy canvas owner session.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

from fastapi import WebSocket

from services.kitty.infra.redis.kitty_session_redis import load_kitty_live_context
from services.kitty.routing.diagram_agent_context import build_diagram_agent_payload
from services.kitty.session.canvas_owner import (
    canvas_owner_available,
    find_canvas_owner_binding,
)

logger = logging.getLogger(__name__)

_OWNER_WAIT_SEC = 8.0
_OWNER_POLL_SEC = 0.25


class CanvasOwnerBinding:
    """Live desktop owner used by WorkBuddy tools."""

    def __init__(
        self,
        voice_session_id: str,
        session: dict[str, Any],
        websocket: Optional[WebSocket],
        scope: str,
    ) -> None:
        self.voice_session_id = voice_session_id
        self.session = session
        self.websocket = websocket
        self.scope = scope

    @property
    def is_remote(self) -> bool:
        """True when the owner tab lives on another Uvicorn worker."""
        return self.websocket is None

    @property
    def session_context(self) -> dict[str, Any]:
        """Mutable Kitty session context."""
        ctx = self.session.get("context")
        if isinstance(ctx, dict):
            return ctx
        fresh: dict[str, Any] = {}
        self.session["context"] = fresh
        return fresh

    @property
    def diagram_type(self) -> str:
        """Diagram type from the owner session."""
        raw = self.session.get("diagram_type") or self.session_context.get("diagram_type")
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
        return "mind_map"


def local_owner_binding(user_id: int, scope: str) -> Optional[CanvasOwnerBinding]:
    """Process-local owner binding, if the canvas tab is on this worker."""
    found = find_canvas_owner_binding(user_id, scope)
    if found is None:
        return None
    voice_session_id, session, websocket = found
    return CanvasOwnerBinding(voice_session_id, session, websocket, scope)


async def remote_owner_binding(user_id: int, scope: str) -> CanvasOwnerBinding:
    """Owner lease on another worker; live context comes from Redis."""
    session: dict[str, Any] = {
        "user_id": user_id,
        "diagram_session_id": scope,
        "context": {},
    }
    binding = CanvasOwnerBinding(
        f"workbuddy-remote:{user_id}:{scope}",
        session,
        None,
        scope,
    )
    await refresh_owner_live_context(binding)
    return binding


async def wait_for_canvas_owner(
    user_id: int,
    scope: str,
    *,
    timeout_sec: float = _OWNER_WAIT_SEC,
) -> Optional[CanvasOwnerBinding]:
    """Poll until the desktop canvas owner is local or leased in Redis."""
    deadline = asyncio.get_running_loop().time() + timeout_sec
    while True:
        binding = local_owner_binding(user_id, scope)
        if binding is not None:
            return binding
        if await canvas_owner_available(user_id, scope):
            logger.info(
                "[WorkBuddy] owner present elsewhere user=%s scope=%s",
                user_id,
                scope,
            )
            return await remote_owner_binding(user_id, scope)
        if asyncio.get_running_loop().time() >= deadline:
            logger.warning("[WorkBuddy] no canvas owner user=%s scope=%s", user_id, scope)
            return None
        await asyncio.sleep(_OWNER_POLL_SEC)


async def refresh_owner_live_context(binding: CanvasOwnerBinding) -> dict[str, Any]:
    """Overlay Redis live_spec onto the owner session context."""
    live = await load_kitty_live_context(binding.scope)
    ctx = binding.session_context
    if isinstance(live, dict):
        live_data = live.get("diagram_data")
        if isinstance(live_data, dict) and live_data:
            ctx["diagram_data"] = live_data
        live_type = live.get("diagram_type")
        if isinstance(live_type, str) and live_type.strip():
            ctx["diagram_type"] = live_type.strip()
            binding.session["diagram_type"] = live_type.strip()
        for key in (
            "selected_nodes",
            "diagram_display_title",
            "is_learning_sheet",
            "generation_source",
            "practice_locked",
            "drag_practice",
            "capabilities",
        ):
            if key in live:
                ctx[key] = live[key]
    return ctx


async def live_diagram_snapshot(binding: CanvasOwnerBinding) -> dict[str, Any]:
    """Live canvas snapshot with node UUIDs for WorkBuddy tools."""
    ctx = await refresh_owner_live_context(binding)
    payload = build_diagram_agent_payload(ctx, diagram_type=binding.diagram_type)
    diagram_data = ctx.get("diagram_data")
    nodes = diagram_data.get("nodes") if isinstance(diagram_data, dict) else None
    if isinstance(nodes, list):
        slim_nodes: list[dict[str, Any]] = []
        node_ids: list[str] = []
        for node in nodes:
            if not isinstance(node, dict) or not node.get("id"):
                continue
            node_id = str(node.get("id"))
            node_ids.append(node_id)
            row: dict[str, Any] = {
                "id": node_id,
                "text": node.get("text") or node.get("label") or "",
                "type": node.get("type"),
            }
            data = node.get("data")
            if isinstance(data, dict):
                role = data.get("doubleBubbleRole") or data.get("multiFlowRole") or data.get("nodeType")
                if isinstance(role, str) and role.strip():
                    row["role"] = role.strip()
                group_index = data.get("groupIndex")
                if isinstance(group_index, int):
                    row["index"] = group_index
                parent_id = data.get("parentCategoryId") or data.get("parentStepId")
                if isinstance(parent_id, str) and parent_id.strip():
                    row["parent_id"] = parent_id.strip()
            slim_nodes.append(row)
        payload["nodes"] = slim_nodes
        payload["node_ids"] = node_ids
    connections = diagram_data.get("connections") if isinstance(diagram_data, dict) else None
    if isinstance(connections, list):
        slim_edges: list[dict[str, Any]] = []
        for edge in connections:
            if not isinstance(edge, dict):
                continue
            source = edge.get("source")
            target = edge.get("target")
            if not source or not target:
                continue
            slim_edges.append(
                {
                    "id": edge.get("id"),
                    "source": source,
                    "target": target,
                    "label": edge.get("label") or "",
                }
            )
        payload["connections"] = slim_edges
    payload["scope"] = binding.scope
    payload["selected_nodes"] = ctx.get("selected_nodes") or []
    learning_sheet = ctx.get("is_learning_sheet") or (
        isinstance(diagram_data, dict) and diagram_data.get("is_learning_sheet")
    )
    payload["is_learning_sheet"] = bool(learning_sheet)
    payload["generation_source"] = ctx.get("generation_source")
    payload["title"] = ctx.get("diagram_display_title")
    payload["practice_locked"] = bool(ctx.get("practice_locked"))
    if isinstance(ctx.get("drag_practice"), dict):
        payload["drag_practice"] = ctx.get("drag_practice")
    if isinstance(ctx.get("capabilities"), dict):
        payload["capabilities"] = ctx.get("capabilities")
    payload["diagram_type"] = binding.diagram_type
    return payload
