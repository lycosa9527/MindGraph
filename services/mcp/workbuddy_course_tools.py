"""WorkBuddy MCP tools for 作品库 interactive pages.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Optional

from mcp.server.mcpserver import Context, MCPServer

from services.library.course_resource_share_access import (
    COURSE_SHARE_EXPIRE_PRESETS,
    course_share_expires_at,
    course_share_keeps_saved_link,
    course_share_update_body,
    course_share_viewer_cap,
)
from services.workbuddy.course_resource import pack_course_tool_upload
from services.workbuddy.handoff import mint_workbuddy_open_url
from services.workbuddy.http import rest_error, rest_json, rest_multipart
from services.workbuddy.library import sanitize_course_share_token
from services.workbuddy.mcp_auth import header_value, mcp_tool_session
from services.workbuddy.teacher_handout import wrap_teacher_diagram_html
from utils.auth.course_resource_host import allowed_app_origin, hostname_from_host_header
from utils.auth.school_public_host import school_origin_from_request_host
from utils.public_https_url import is_loopback_host, public_background_base_url


def _json(payload: dict[str, Any]) -> str:
    """Serialize a tool result."""
    return json.dumps(payload, ensure_ascii=False)


async def _headers(ctx: Optional[Context]) -> tuple[Optional[dict[str, str]], Optional[int], str]:
    """Auth headers for the loopback REST hop."""
    return await mcp_tool_session(ctx)


def course_share_origin(host_header: str = "") -> str:
    """Same public origin as 复制链接: school host, else the app origin."""
    school = school_origin_from_request_host(host_header)
    if school:
        return school
    public = (public_background_base_url() or "").rstrip("/")
    if public:
        return public
    hostname = hostname_from_host_header(host_header)
    if not hostname:
        return ""
    scheme = "http" if is_loopback_host(hostname) or hostname.endswith(".localhost") else "https"
    return allowed_app_origin(scheme, host_header)


def _mcp_host(ctx: Optional[Context]) -> str:
    """Host header from the MCP request, or empty."""
    if ctx is None:
        return ""
    try:
        incoming = ctx.headers
    except ValueError:
        return ""
    if incoming is None:
        return ""
    headers: Mapping[str, str] = incoming
    return header_value(headers, "host")


def _share_url(share_path: str, origin: str = "") -> str:
    """Absolute 复制链接 for a `/c/{token}` path."""
    base = (origin or course_share_origin()).rstrip("/")
    path = share_path if share_path.startswith("/") else f"/{share_path}"
    if not base:
        return path
    return f"{base}{path}"


def _text_or_none(value: object) -> str | None:
    """Strip a payload field, or None when it is empty."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def course_tool_result(
    payload: dict[str, Any],
    open_url: str = "",
    origin: str = "",
) -> dict[str, Any]:
    """One result for save, share, list, and open.

    ``share_url`` is the durable 复制链接. ``open_url`` only logs the WorkBuddy browser in.
    """
    share_path = str(payload.get("share_path") or "")
    share_url = _share_url(share_path, origin) if share_path else ""
    result: dict[str, Any] = {
        "ok": True,
        "id": payload.get("id"),
        "title": payload.get("title"),
        "share_path": share_path,
        "share_url": share_url,
        "share_expires_at": _text_or_none(payload.get("share_expires_at")),
        "share_max_viewers": payload.get("share_max_viewers"),
        "share_viewer_count": payload.get("share_viewer_count") or 0,
        "markdown_link": f"[分享互动网页]({share_url})" if share_url else "",
    }
    if open_url:
        result["open_url"] = open_url
    return result


def _share_body(share_expire: str, share_max_viewers: int) -> tuple[dict[str, Any] | None, str]:
    """Build the new-upload 复制链接 PATCH body, or an error code."""
    preset = (share_expire or "1d").strip().lower() or "1d"
    if preset not in COURSE_SHARE_EXPIRE_PRESETS:
        return None, "invalid_share_expire"
    viewers, viewer_error = course_share_viewer_cap(share_max_viewers)
    if viewer_error:
        return None, viewer_error
    expires = course_share_expires_at(preset)
    return {
        "share_expires_at": expires.isoformat() if expires else None,
        "share_max_viewers": viewers,
    }, ""


def _keeps_upload_defaults(share_expire: str, share_max_viewers: int) -> bool:
    """True when a new upload can keep the library default 1-day unlimited share."""
    preset = (share_expire or "1d").strip().lower() or "1d"
    viewers, viewer_error = course_share_viewer_cap(share_max_viewers)
    return preset == "1d" and viewers is None and not viewer_error


async def _store_course_page(
    *,
    headers: dict[str, str],
    user_id: int,
    ctx: Context | None,
    title: str,
    html: str = "",
    filename: str = "index.html",
    files_json: str = "",
    share_expire: str,
    share_max_viewers: int,
) -> str:
    """Upload one interactive page and apply share settings when they differ from the default."""
    share_body, share_error = _share_body(share_expire, share_max_viewers)
    if share_body is None:
        return _json({"ok": False, "error": share_error})
    packed, pack_error = pack_course_tool_upload(
        html=html,
        filename=filename,
        files_json=files_json,
    )
    if packed is None:
        return pack_error
    payload_bytes, upload_name, content_type = packed
    status, payload = await rest_multipart(
        "/api/my-library/course-resources",
        headers,
        data={"title": title},
        files={"file": (upload_name, payload_bytes, content_type)},
        timeout_sec=180.0,
    )
    if status >= 400 or not isinstance(payload, dict):
        return rest_error(status, payload)
    if not _keeps_upload_defaults(share_expire, share_max_viewers):
        resource_id = str(payload.get("id") or "")
        status, payload = await rest_json(
            "PATCH",
            f"/api/my-library/course-resources/{resource_id}/share",
            headers,
            json_body=share_body,
        )
        if status >= 400 or not isinstance(payload, dict):
            return rest_error(status, payload)
    return _json(await _with_open_url(payload, user_id, ctx))


def register_workbuddy_course_tools(mcp: MCPServer) -> None:
    """Attach 作品库 interactive-page tools."""

    @mcp.tool()
    async def save_course_resource(
        html: str = "",
        title: str = "",
        filename: str = "index.html",
        files_json: str = "",
        share_expire: str = "1d",
        share_max_viewers: int = 0,
        ctx: Context | None = None,
    ) -> str:
        """
        Create an interactive page in 我的作品库 → 互动网页 and return its share link.

        This is the same upload as the library. Prefer one self-contained HTML file.
        For an interactive MindGraph diagram, copy examples/mindgraph-canvas.html
        and replace the boot spec, or call save_interactive_diagram.
        Use files_json for video, audio, wasm, sqlite, or large images.
        share_expire is 1d, 7d, 30d, or never. share_max_viewers 0 means unlimited.
        share_url matches 复制链接. open_url only opens the page in WorkBuddy.
        """
        headers, user_id, error = await _headers(ctx)
        if error:
            return error
        return await _store_course_page(
            headers=headers or {},
            user_id=int(user_id or 0),
            ctx=ctx,
            title=title,
            html=html,
            filename=filename,
            files_json=files_json,
            share_expire=share_expire,
            share_max_viewers=share_max_viewers,
        )

    @mcp.tool()
    async def save_interactive_diagram(
        title: str,
        diagram_type: str,
        spec_json: str,
        language: str = "zh",
        canvas_only: bool = True,
        share_expire: str = "1d",
        share_max_viewers: int = 0,
        ctx: Context | None = None,
    ) -> str:
        """
        Save a MindGraph diagram as a local interactive HTML page.

        Starts from the teacher handout mindgraph-teacher.html. canvas_only
        defaults true: gallery and other chrome are stripped, canvas stays.
        spec_json is the diagram spec object. Then the page is stored like
        save_course_resource and share_url matches 复制链接.
        """
        headers, user_id, error = await _headers(ctx)
        if error:
            return error
        try:
            parsed = json.loads(spec_json)
        except json.JSONDecodeError:
            return _json({"ok": False, "error": "invalid_spec_json"})
        if not isinstance(parsed, dict):
            return _json({"ok": False, "error": "invalid_spec_json"})
        html, wrap_error = wrap_teacher_diagram_html(
            title=title,
            diagram_type=diagram_type,
            spec=parsed,
            language=language,
            canvas_only=canvas_only,
        )
        if html is None:
            return _json({"ok": False, "error": wrap_error})
        return await _store_course_page(
            headers=headers or {},
            user_id=int(user_id or 0),
            ctx=ctx,
            title=title,
            html=html,
            share_expire=share_expire,
            share_max_viewers=share_max_viewers,
        )

    @mcp.tool()
    async def list_course_resources(ctx: Context | None = None) -> str:
        """List interactive pages saved in 我的作品库."""
        headers, _user_id, error = await _headers(ctx)
        if error:
            return error
        status, payload = await rest_json("GET", "/api/my-library/course-resources", headers or {})
        if status >= 400:
            return rest_error(status, payload)
        items = payload.get("items") if isinstance(payload, dict) else None
        rows = items if isinstance(items, list) else []
        origin = course_share_origin(_mcp_host(ctx))
        slim = [course_tool_result(row, origin=origin) for row in rows if isinstance(row, dict)]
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
        status, payload = await rest_json("GET", "/api/my-library/course-resources", headers or {})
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
        origin = course_share_origin(_mcp_host(ctx))
        open_url = await mint_workbuddy_open_url(int(user_id or 0), share_path, public_base=origin)
        if not open_url:
            return _json({"ok": False, "error": "handoff_unavailable"})
        return _json(course_tool_result(match, open_url, origin))

    @mcp.tool()
    async def share_course_resource(
        resource_id: str,
        share_expire: str = "",
        share_max_viewers: int = -1,
        ctx: Context | None = None,
    ) -> str:
        """
        Return share_url for a saved interactive page.

        Omit share_expire and share_max_viewers to keep the remaining expiry
        and viewer cap, same as 复制链接. Pass 1d, 7d, 30d, or never, and a
        viewer cap, only when changing those settings. share_max_viewers 0
        means unlimited.
        """
        headers, user_id, error = await _headers(ctx)
        if error:
            return error
        cleaned_id = resource_id.strip()
        if not cleaned_id:
            return _json({"ok": False, "error": "need_id"})
        status, listed = await rest_json("GET", "/api/my-library/course-resources", headers or {})
        if status >= 400:
            return rest_error(status, listed)
        items = listed.get("items") if isinstance(listed, dict) else None
        rows = [row for row in items if isinstance(row, dict)] if isinstance(items, list) else []
        match = next((row for row in rows if str(row.get("id") or "") == cleaned_id), None)
        if match is None:
            return _json({"ok": False, "error": "not_found"})
        share_body, share_error = course_share_update_body(
            saved_expires_at=match.get("share_expires_at"),
            saved_max_viewers=match.get("share_max_viewers"),
            share_expire=share_expire,
            share_max_viewers=share_max_viewers,
        )
        if share_body is None:
            return _json({"ok": False, "error": share_error})
        if course_share_keeps_saved_link(
            share_expire,
            share_max_viewers,
            match.get("share_expires_at"),
        ):
            return _json(await _with_open_url(match, int(user_id or 0), ctx))
        status, payload = await rest_json(
            "PATCH",
            f"/api/my-library/course-resources/{cleaned_id}/share",
            headers or {},
            json_body=share_body,
        )
        if status >= 400 or not isinstance(payload, dict):
            return rest_error(status, payload)
        return _json(await _with_open_url(payload, int(user_id or 0), ctx))


async def _with_open_url(
    payload: dict[str, Any],
    user_id: int,
    ctx: Context | None,
) -> dict[str, Any]:
    """Attach the WorkBuddy open_url to a course tool result."""
    share_path = str(payload.get("share_path") or "")
    origin = course_share_origin(_mcp_host(ctx))
    open_url = ""
    if share_path and user_id:
        open_url = await mint_workbuddy_open_url(user_id, share_path, public_base=origin) or ""
    return course_tool_result(payload, open_url, origin)


def _match_course(
    rows: list[dict[str, Any]],
    *,
    resource_id: str,
    token: str,
    title: str,
) -> dict[str, Any] | str | None:
    """Find one saved page by id, share token, or title."""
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
