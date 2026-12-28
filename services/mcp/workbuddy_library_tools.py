"""WorkBuddy MCP library folder, export, and learning-sheet tools.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
from typing import Any, Optional

from mcp.server.mcpserver import Context, MCPServer

from services.workbuddy.canvas import apply_canvas_command
from services.workbuddy.handoff import mint_workbuddy_open_url
from services.workbuddy.http import rest_error, rest_json
from services.workbuddy.library import (
    list_all_diagrams,
    open_url_for_diagram,
    resolve_diagram,
    sanitize_share_token,
)
from services.workbuddy.mcp_auth import mcp_tool_session


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


async def _headers(ctx: Optional[Context]) -> tuple[Optional[dict[str, str]], Optional[int], str]:
    return await mcp_tool_session(ctx)


def register_workbuddy_library_tools(mcp: MCPServer) -> None:
    """Attach remaining library tools."""

    @mcp.tool()
    async def list_folders(ctx: Context | None = None) -> str:
        """List diagram folders."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        status, payload = await rest_json("GET", "/api/diagram-folders", headers or {})
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "result": payload})

    @mcp.tool()
    async def create_folder(
        name: str,
        style: str = "blue",
        ctx: Context | None = None,
    ) -> str:
        """Create a diagram folder."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        status, payload = await rest_json(
            "POST",
            "/api/diagram-folders",
            headers or {},
            json_body={"name": name, "style": style},
        )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "folder": payload})

    @mcp.tool()
    async def rename_folder(
        folder_id: str,
        name: str = "",
        style: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Rename or restyle a folder."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        body: dict[str, Any] = {}
        if name:
            body["name"] = name
        if style:
            body["style"] = style
        status, payload = await rest_json(
            "PATCH",
            f"/api/diagram-folders/{folder_id}",
            headers or {},
            json_body=body,
        )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "folder": payload})

    @mcp.tool()
    async def delete_folder(
        folder_id: str,
        confirm: bool = False,
        ctx: Context | None = None,
    ) -> str:
        """Delete a folder. Diagrams become unfiled."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        if not confirm:
            return _json({"ok": False, "error": "needs_confirm"})
        status, payload = await rest_json(
            "DELETE",
            f"/api/diagram-folders/{folder_id}",
            headers or {},
        )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "result": payload})

    @mcp.tool()
    async def move_diagram_to_folder(
        diagram_id: str,
        folder_id: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Move a diagram into a folder, or unfile when folder_id is empty."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        status, payload = await rest_json(
            "POST",
            f"/api/diagrams/{diagram_id}/folder",
            headers or {},
            json_body={"folder_id": folder_id or None},
        )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "result": payload})

    @mcp.tool()
    async def save_diagram_to_folder(
        diagram_id: str,
        folder_id: str,
        ctx: Context | None = None,
    ) -> str:
        """Save the open canvas into a folder."""
        _headers_map, user_id, error = await _headers(ctx)
        if error:
            return error
        return await apply_canvas_command(
            int(user_id or 0),
            diagram_id,
            "save",
            {"folder_id": folder_id},
        )

    @mcp.tool()
    async def export_diagram(
        diagram_id: str,
        export_format: str = "png",
        ctx: Context | None = None,
    ) -> str:
        """Export the open canvas (png/svg/pdf/mg/clipboard/worksheet_docx)."""
        _headers_map, user_id, error = await _headers(ctx)
        if error:
            return error
        return await apply_canvas_command(
            int(user_id or 0),
            diagram_id,
            "export",
            {"format": export_format},
        )

    @mcp.tool()
    async def list_learning_sheets(ctx: Context | None = None) -> str:
        """List library diagrams marked as learning sheets, plus saved sheet files."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        status, rows = await list_all_diagrams(headers or {})
        if status >= 400:
            return rest_error(status, rows)
        sheets = [row for row in rows if row.get("is_learning_sheet")]
        file_status, files = await rest_json("GET", "/api/my-library/learning-sheets", headers or {})
        if file_status >= 400:
            return rest_error(file_status, files)
        return _json(
            {
                "ok": True,
                "diagrams": sheets,
                "files": files,
            }
        )

    @mcp.tool()
    async def open_gallery(ctx: Context | None = None) -> str:
        """Open the MindGraph gallery (/mindgraph) in the WorkBuddy in-app browser."""
        _headers_map, user_id, error = await _headers(ctx)
        if error:
            return error
        url = await mint_workbuddy_open_url(int(user_id or 0), "/mindgraph")
        if not url:
            return _json({"ok": False, "error": "handoff_unavailable"})
        return _json({"ok": True, "open_url": url, "markdown_link": f"[打开首页]({url})"})

    @mcp.tool()
    async def list_snapshots(diagram_id: str, ctx: Context | None = None) -> str:
        """List saved snapshots for a library diagram."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        status, payload = await rest_json(
            "GET",
            f"/api/diagrams/{diagram_id}/snapshots",
            headers or {},
        )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "snapshots": payload})

    @mcp.tool()
    async def export_diagram_png(diagram_id: str, ctx: Context | None = None) -> str:
        """Render a library PNG when the user wants a picture of a saved diagram."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        status, payload = await rest_json(
            "GET",
            f"/api/diagrams/{diagram_id}/png",
            headers or {},
        )
        if status >= 400:
            return rest_error(status, payload)
        return _json({"ok": True, "png": payload})

    @mcp.tool()
    async def open_learning_sheet(
        diagram_id: str = "",
        title: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Open a saved learning sheet on the canvas."""
        headers, user_id, error = await _headers(ctx)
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
                "is_learning_sheet": diagram.get("is_learning_sheet"),
                "open_url": url,
                "markdown_link": f"[打开学习单]({url})",
            }
        )

    @mcp.tool()
    async def open_share(
        token: str = "",
        url: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Open a diagram share link (/l/:token) in the WorkBuddy in-app browser."""
        _headers_map, user_id, error = await _headers(ctx)
        if error:
            return error
        share_token = sanitize_share_token(token or url)
        if not share_token:
            return _json({"ok": False, "error": "invalid_share_token"})
        open_url = await mint_workbuddy_open_url(int(user_id or 0), f"/l/{share_token}")
        if not open_url:
            return _json({"ok": False, "error": "handoff_unavailable"})
        return _json(
            {
                "ok": True,
                "token": share_token,
                "open_url": open_url,
                "markdown_link": f"[打开分享]({open_url})",
            }
        )
