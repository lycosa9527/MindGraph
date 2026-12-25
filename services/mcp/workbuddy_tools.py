"""WorkBuddy MCP tools: library, live canvas, teaching.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
from typing import Any, Optional

from mcp.server.mcpserver import Context, MCPServer

from services.workbuddy.canvas import apply_canvas_command, require_owner
from services.workbuddy.handoff import mint_workbuddy_open_url
from services.workbuddy.http import rest_error, rest_json
from services.workbuddy.library import (
    create_blank_diagram,
    list_all_diagrams,
    match_diagrams_by_title,
    open_url_for_diagram,
    resolve_diagram,
)
from services.workbuddy.mcp_auth import mcp_tool_session
from services.workbuddy.owner import live_diagram_snapshot
from services.workbuddy.payload import parse_tool_payload

_LONG_COMMANDS = frozenset(
    {
        "auto_complete",
        "topic_generate",
        "translate",
        "auto_complete_branch",
        "ai_subgraph",
        "doc_generate_text",
        "document_summary_text",
        "web_generate",
        "concept_generate",
        "one_sentence",
        "teach_students",
    }
)


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


async def _session(ctx: Optional[Context]) -> tuple[Optional[dict[str, str]], Optional[int], str]:
    return await mcp_tool_session(ctx)


def register_workbuddy_tools(mcp: MCPServer) -> None:
    """Attach native canvas and library tools to the MindGraph MCP server."""

    @mcp.tool()
    async def list_diagrams(ctx: Context | None = None) -> str:
        """List saved diagrams in the user's library."""
        headers, _user_id, error = await _session(ctx)
        if error:
            return error
        status, rows = await list_all_diagrams(headers or {})
        if status >= 400:
            return rest_error(status, rows)
        slim = [
            {
                "id": row.get("id"),
                "title": row.get("title"),
                "diagram_type": row.get("diagram_type"),
                "is_learning_sheet": row.get("is_learning_sheet"),
                "share_role": row.get("share_role"),
                "folder_id": row.get("folder_id"),
                "is_pinned": row.get("is_pinned"),
            }
            for row in rows
        ]
        return _json({"ok": True, "diagrams": slim})

    @mcp.tool()
    async def search_diagrams(query: str, ctx: Context | None = None) -> str:
        """Search library diagrams by title."""
        headers, _user_id, error = await _session(ctx)
        if error:
            return error
        status, rows = await list_all_diagrams(headers or {})
        if status >= 400:
            return rest_error(status, rows)
        matches = match_diagrams_by_title(rows, query)
        return _json({"ok": True, "diagrams": matches})

    @mcp.tool()
    async def open_diagram(
        diagram_id: str = "",
        title: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Open a saved diagram in the WorkBuddy in-app browser. Pass id or spoken title."""
        headers, user_id, error = await _session(ctx)
        if error:
            return error
        diagram, resolve_error = await resolve_diagram(
            headers or {},
            diagram_id=diagram_id,
            title=title,
        )
        if diagram is None:
            return resolve_error
        diagram_id_found = str(diagram.get("id") or "")
        dtype = str(diagram.get("diagram_type") or "mind_map")
        url = await open_url_for_diagram(int(user_id or 0), diagram_id_found, dtype)
        if not url:
            return _json({"ok": False, "error": "handoff_unavailable"})
        return _json(
            {
                "ok": True,
                "diagram_id": diagram_id_found,
                "title": diagram.get("title"),
                "diagram_type": dtype,
                "open_url": url,
                "markdown_link": f"[打开画布]({url})",
                "hint": "Open this link in the WorkBuddy browser, keep the tab open, then edit.",
            }
        )

    @mcp.tool()
    async def create_diagram(
        title: str,
        diagram_type: str = "mind_map",
        language: str = "zh",
        ctx: Context | None = None,
    ) -> str:
        """Create a blank native diagram, save it, and return an in-app browser link."""
        headers, user_id, error = await _session(ctx)
        if error:
            return error
        created, create_error = await create_blank_diagram(
            headers or {},
            title=title,
            diagram_type=diagram_type,
            language=language,
        )
        if created is None:
            return create_error
        diagram_id = str(created.get("id") or "")
        dtype = str(created.get("diagram_type") or diagram_type)
        url = await open_url_for_diagram(int(user_id or 0), diagram_id, dtype)
        if not url:
            return _json(
                {
                    "ok": False,
                    "error": "handoff_unavailable",
                    "diagram_id": diagram_id,
                    "title": created.get("title"),
                    "diagram_type": dtype,
                }
            )
        return _json(
            {
                "ok": True,
                "diagram_id": diagram_id,
                "title": created.get("title"),
                "diagram_type": dtype,
                "open_url": url,
                "markdown_link": f"[打开画布]({url})",
            }
        )

    @mcp.tool()
    async def open_library(ctx: Context | None = None) -> str:
        """Open 图库 (/my-library) in the WorkBuddy in-app browser."""
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        url = await mint_workbuddy_open_url(int(user_id or 0), "/my-library")
        if not url:
            return _json({"ok": False, "error": "handoff_unavailable"})
        return _json({"ok": True, "open_url": url, "markdown_link": f"[打开图库]({url})"})

    @mcp.tool()
    async def read_diagram(diagram_id: str, ctx: Context | None = None) -> str:
        """Read the live canvas: every node id, role, parent_id, and diagram groups."""
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        live = await apply_canvas_command(int(user_id or 0), diagram_id, "read_live")
        parsed = parse_tool_payload(live)
        if parsed.get("ok") and isinstance(parsed.get("result"), dict):
            return _json({"ok": True, "snapshot": parsed.get("result")})
        if parsed.get("error") == "no_owner":
            return live
        binding, owner_error = await require_owner(int(user_id or 0), diagram_id)
        if binding is None:
            return owner_error or live
        snapshot = await live_diagram_snapshot(binding)
        return _json({"ok": True, "snapshot": snapshot, "live_fallback": True})

    @mcp.tool()
    async def save_diagram(diagram_id: str, ctx: Context | None = None) -> str:
        """Save the open canvas."""
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        return await apply_canvas_command(int(user_id or 0), diagram_id, "save")

    @mcp.tool()
    async def rename_diagram(
        diagram_id: str,
        title: str,
        ctx: Context | None = None,
    ) -> str:
        """Rename a library diagram. Recipients cannot rename."""
        headers, _user_id, error = await _session(ctx)
        if error:
            return error
        status, payload = await rest_json(
            "PUT",
            f"/api/diagrams/{diagram_id}",
            headers or {},
            json_body={"title": title},
        )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "diagram": payload})

    @mcp.tool()
    async def duplicate_diagram(diagram_id: str, ctx: Context | None = None) -> str:
        """Duplicate an owned library diagram."""
        headers, _user_id, error = await _session(ctx)
        if error:
            return error
        status, payload = await rest_json(
            "POST",
            f"/api/diagrams/{diagram_id}/duplicate",
            headers or {},
        )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "diagram": payload})

    @mcp.tool()
    async def pin_diagram(
        diagram_id: str,
        pinned: bool = True,
        ctx: Context | None = None,
    ) -> str:
        """Pin or unpin a library diagram."""
        headers, _user_id, error = await _session(ctx)
        if error:
            return error
        status, payload = await rest_json(
            "POST",
            f"/api/diagrams/{diagram_id}/pin",
            headers or {},
            params={"pinned": str(pinned).lower()},
        )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "result": payload})

    @mcp.tool()
    async def delete_diagram(
        diagram_id: str,
        confirm: bool = False,
        ctx: Context | None = None,
    ) -> str:
        """Delete an owned diagram, or remove a shared diagram from the library."""
        headers, _user_id, error = await _session(ctx)
        if error:
            return error
        if not confirm:
            return _json({"ok": False, "error": "needs_confirm"})
        list_status, rows = await list_all_diagrams(headers or {})
        if list_status >= 400:
            return rest_error(list_status, rows)
        share_role = None
        if isinstance(rows, list):
            for row in rows:
                if str(row.get("id") or "") == diagram_id:
                    share_role = row.get("share_role")
                    break
        if share_role == "recipient":
            status, payload = await rest_json(
                "DELETE",
                f"/api/diagrams/{diagram_id}/shares/me",
                headers or {},
            )
        else:
            status, payload = await rest_json(
                "DELETE",
                f"/api/diagrams/{diagram_id}",
                headers or {},
            )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "result": payload})

    @mcp.tool()
    async def add_node(
        diagram_id: str,
        text: str,
        parent: str = "",
        parent_id: str = "",
        insert: str = "",
        left: str = "",
        right: str = "",
        expected_rev: str = "",
        ctx: Context | None = None,
    ) -> str:
        """
        Add a node on the open canvas.

        Pass insert for the diagram slot: child/sibling, similarity/difference,
        left_difference/right_difference, cause/effect, step/substep, branch/leaf,
        part/subpart. Prefer parent_id from read_diagram. Pass expected_rev from
        the latest snapshot. Double-bubble difference needs left and right texts.
        """
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        params: dict[str, Any] = {"text": text}
        if parent_id:
            params["parent_id"] = parent_id
        elif parent:
            params["node"] = parent
        if insert:
            params["insert"] = insert
        if left:
            params["left"] = left
        if right:
            params["right"] = right
        if expected_rev:
            params["expected_rev"] = expected_rev
        return await apply_canvas_command(int(user_id or 0), diagram_id, "add_node", params)

    @mcp.tool()
    async def update_node(
        diagram_id: str,
        new_text: str,
        node: str = "",
        node_id: str = "",
        expected_rev: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Rename a node on the open canvas. Always pass node_id from read_diagram."""
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        params: dict[str, Any] = {"new_text": new_text, "node": node, "node_id": node_id}
        if expected_rev:
            params["expected_rev"] = expected_rev
        return await apply_canvas_command(
            int(user_id or 0),
            diagram_id,
            "update_node",
            params,
        )

    @mcp.tool()
    async def delete_node(
        diagram_id: str,
        node: str = "",
        node_id: str = "",
        expected_rev: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Delete a node on the open canvas. Always pass node_id from read_diagram."""
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        params: dict[str, Any] = {"node": node, "node_id": node_id}
        if expected_rev:
            params["expected_rev"] = expected_rev
        return await apply_canvas_command(
            int(user_id or 0),
            diagram_id,
            "delete_node",
            params,
        )

    @mcp.tool()
    async def move_node(
        diagram_id: str,
        node: str = "",
        target: str = "",
        relation: str = "child",
        node_id: str = "",
        target_id: str = "",
        expected_rev: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Move or reparent a branch. Prefer node_id and target_id from read_diagram."""
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        params: dict[str, Any] = {
            "node": node,
            "target_node": target,
            "relation": relation,
            "node_id": node_id,
            "target_id": target_id,
        }
        if expected_rev:
            params["expected_rev"] = expected_rev
        return await apply_canvas_command(
            int(user_id or 0),
            diagram_id,
            "move_node",
            params,
        )

    @mcp.tool()
    async def canvas_command(
        diagram_id: str,
        command: str,
        params_json: str = "{}",
        ctx: Context | None = None,
    ) -> str:
        """
        Run a native canvas command on the open map.

        Commands include node ops, AI, chrome, drag practice, and learning sheet.
        params_json is a JSON object. Destructive commands need confirm=true.
        insert_action needs insert matching the diagram type, e.g. similarity or
        difference. Pass expected_rev from the latest snapshot. read_diagram
        lists insert_actions, node roles, and rev.
        """
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        try:
            params = json.loads(params_json) if params_json.strip() else {}
        except json.JSONDecodeError:
            return _json({"ok": False, "error": "invalid_params_json"})
        if not isinstance(params, dict):
            return _json({"ok": False, "error": "invalid_params_json"})
        timeout = 180.0 if command in _LONG_COMMANDS else 20.0
        return await apply_canvas_command(
            int(user_id or 0),
            diagram_id,
            command,
            params,
            timeout_sec=timeout,
        )

    @mcp.tool()
    async def start_drag_practice(
        diagram_id: str,
        mode: str = "random",
        ctx: Context | None = None,
    ) -> str:
        """Start classroom drag practice: random, full, or custom."""
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        await apply_canvas_command(int(user_id or 0), diagram_id, "open_drag_practice")
        return await apply_canvas_command(
            int(user_id or 0),
            diagram_id,
            "start_drag_practice",
            {"mode": mode},
        )

    @mcp.tool()
    async def drop_drag_practice_chip(
        diagram_id: str,
        chip: str,
        blank: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Place a spoken chip onto a drag-practice blank."""
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        return await apply_canvas_command(
            int(user_id or 0),
            diagram_id,
            "drop_drag_practice_chip",
            {"chip": chip, "blank": blank},
        )

    @mcp.tool()
    async def start_learning_sheet(
        diagram_id: str,
        mode: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Turn the open diagram into a learning sheet: full, random, or custom."""
        _headers, user_id, error = await _session(ctx)
        if error:
            return error
        if not mode:
            return _json(
                {
                    "ok": False,
                    "error": "need_blank_mode",
                    "ask": "全部留空 / 随机留空 / 自定义",
                }
            )
        started = await apply_canvas_command(
            int(user_id or 0),
            diagram_id,
            "start_learning_sheet",
            {"mode": mode},
        )
        parsed = parse_tool_payload(started)
        if parsed.get("ok"):
            await apply_canvas_command(int(user_id or 0), diagram_id, "save_learning_sheet")
        return started
