"""WorkBuddy MCP tools for 成果库 interactive pages.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
from typing import Any, Optional

from mcp.server.mcpserver import Context, MCPServer

from services.workbuddy.course_resource import pack_course_tool_upload
from services.workbuddy.handoff import mint_workbuddy_open_url
from services.workbuddy.http import rest_error, rest_json, rest_multipart
from services.workbuddy.library import sanitize_course_share_token
from services.workbuddy.mcp_auth import mcp_tool_session
from utils.public_https_url import public_background_base_url


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


async def _headers(ctx: Optional[Context]) -> tuple[Optional[dict[str, str]], Optional[int], str]:
    return await mcp_tool_session(ctx)


def _share_url(share_path: str) -> str:
    origin = (public_background_base_url() or "").rstrip("/")
    path = share_path if share_path.startswith("/") else f"/{share_path}"
    if not origin:
        return path
    return f"{origin}{path}"


def _course_result(payload: dict[str, Any], open_url: str = "") -> dict[str, Any]:
    share_path = str(payload.get("share_path") or "")
    share_url = _share_url(share_path) if share_path else ""
    result: dict[str, Any] = {
        "ok": True,
        "id": payload.get("id"),
        "title": payload.get("title"),
        "share_path": share_path,
        "share_url": share_url,
        "markdown_link": f"[打开互动网页]({open_url or share_url})" if (open_url or share_url) else "",
    }
    if open_url:
        result["open_url"] = open_url
    return result


def register_workbuddy_course_tools(mcp: MCPServer) -> None:
    """Attach 成果库 interactive-page tools."""

    @mcp.tool()
    async def save_course_resource(
        html: str = "",
        title: str = "",
        filename: str = "index.html",
        files_json: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Save an interactive HTML page or site into 我的成果库 → 互动网页."""
        headers, user_id, error = await _headers(ctx)
        if error:
            return error
        packed, pack_error = pack_course_tool_upload(
            html=html,
            filename=filename,
            files_json=files_json,
        )
        if packed is None:
            return pack_error
        payload_bytes, upload_name, content_type = packed
        status, payload = await rest_multipart(
            "/api/library-course-resources",
            headers or {},
            data={"title": title},
            files={"file": (upload_name, payload_bytes, content_type)},
            timeout_sec=180.0,
        )
        if status >= 400 or not isinstance(payload, dict):
            return rest_error(status, payload)
        share_path = str(payload.get("share_path") or "")
        open_url = ""
        if share_path:
            open_url = await mint_workbuddy_open_url(int(user_id or 0), share_path) or ""
        return _json(_course_result(payload, open_url))

    @mcp.tool()
    async def list_course_resources(ctx: Context | None = None) -> str:
        """List interactive pages saved in 我的成果库."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        status, payload = await rest_json("GET", "/api/library-course-resources", headers or {})
        if status >= 400:
            return rest_error(status, payload)
        items = payload.get("items") if isinstance(payload, dict) else None
        rows = items if isinstance(items, list) else []
        slim = [
            {
                "id": row.get("id"),
                "title": row.get("title"),
                "share_path": row.get("share_path"),
                "share_url": _share_url(str(row.get("share_path") or "")),
            }
            for row in rows
            if isinstance(row, dict)
        ]
        return _json({"ok": True, "courses": slim})

    @mcp.tool()
    async def open_course_resource(
        resource_id: str = "",
        token: str = "",
        title: str = "",
        ctx: Context | None = None,
    ) -> str:
        """Open a saved interactive page in the WorkBuddy in-app browser."""
        headers, user_id, error = await _headers(ctx)
        if error:
            return error
        status, payload = await rest_json("GET", "/api/library-course-resources", headers or {})
        if status >= 400:
            return rest_error(status, payload)
        items = payload.get("items") if isinstance(payload, dict) else None
        rows = [row for row in items if isinstance(row, dict)] if isinstance(items, list) else []
        match = _match_course(rows, resource_id=resource_id, token=token, title=title)
        if match is None:
            return _json({"ok": False, "error": "not_found"})
        if isinstance(match, str):
            return match
        share_path = str(match.get("share_path") or "")
        open_url = await mint_workbuddy_open_url(int(user_id or 0), share_path)
        if not open_url:
            return _json({"ok": False, "error": "handoff_unavailable"})
        return _json(_course_result(match, open_url))


def _match_course(
    rows: list[dict[str, Any]],
    *,
    resource_id: str,
    token: str,
    title: str,
) -> dict[str, Any] | str | None:
    cleaned_id = resource_id.strip()
    if cleaned_id:
        for row in rows:
            if str(row.get("id") or "") == cleaned_id:
                return row
        return None
    share_token = sanitize_course_share_token(token)
    if share_token:
        for row in rows:
            if str(row.get("share_token") or "") == share_token:
                return row
            path = str(row.get("share_path") or "")
            if path.endswith(f"/{share_token}"):
                return row
        return None
    needle = title.strip().lower()
    if not needle:
        return _json({"ok": False, "error": "need_id_token_or_title"})
    exact = [row for row in rows if str(row.get("title") or "").strip().lower() == needle]
    matches = exact or [row for row in rows if needle in str(row.get("title") or "").strip().lower()]
    if not matches:
        return None
    if len(matches) > 1:
        return _json(
            {
                "ok": False,
                "error": "ambiguous_title",
                "matches": [{"id": row.get("id"), "title": row.get("title")} for row in matches[:8]],
            }
        )
    return matches[0]
