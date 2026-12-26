"""Pack WorkBuddy interactive-page uploads for 成果库.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import PurePosixPath
from typing import Any, Optional

from services.library.course_resource_pack import (
    ALLOWED_COURSE_SUFFIXES,
    MAX_COURSE_FILES,
    MAX_COURSE_UNPACKED_BYTES,
    MAX_COURSE_ZIP_BYTES,
)

_TEXT_SUFFIXES = frozenset(
    {
        ".html",
        ".htm",
        ".css",
        ".js",
        ".mjs",
        ".json",
        ".map",
        ".txt",
        ".csv",
        ".svg",
    }
)


def _json_error(code: str) -> str:
    return json.dumps({"ok": False, "error": code}, ensure_ascii=False)


def _safe_relative_path(raw: str) -> Optional[str]:
    text = (raw or "").replace("\\", "/").strip().lstrip("/")
    if not text or text.endswith("/"):
        return None
    path = PurePosixPath(text)
    if path.is_absolute() or ".." in path.parts:
        return None
    if any(part in {"", ".", ".."} for part in path.parts):
        return None
    suffix = path.suffix.lower()
    if suffix not in ALLOWED_COURSE_SUFFIXES:
        return None
    return path.as_posix()


def _file_bytes(path: str, value: object) -> Optional[bytes]:
    if not isinstance(value, str):
        return None
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in _TEXT_SUFFIXES:
        return value.encode("utf-8")
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError):
        return None


def pack_course_tool_upload(
    *,
    html: str = "",
    filename: str = "index.html",
    files_json: str = "",
) -> tuple[Optional[tuple[bytes, str, str]], str]:
    """Return upload bytes, filename, and content type, or an MCP error JSON."""
    packed_files = (files_json or "").strip()
    if packed_files:
        return _pack_files_json(packed_files)
    payload = (html or "").encode("utf-8")
    if not payload.strip():
        return None, _json_error("need_html_or_files")
    if len(payload) > MAX_COURSE_ZIP_BYTES:
        return None, _json_error("course_too_large")
    name = (filename or "index.html").strip() or "index.html"
    lowered = name.lower()
    if not (lowered.endswith(".html") or lowered.endswith(".htm")):
        name = "index.html"
    return (payload, name, "text/html"), ""


def _pack_files_json(raw: str) -> tuple[Optional[tuple[bytes, str, str]], str]:
    try:
        parsed: Any = json.loads(raw)
    except json.JSONDecodeError:
        return None, _json_error("invalid_files_json")
    if not isinstance(parsed, dict) or not parsed:
        return None, _json_error("invalid_files_json")
    if len(parsed) > MAX_COURSE_FILES:
        return None, _json_error("course_too_many_files")
    files: dict[str, bytes] = {}
    total = 0
    for key, value in parsed.items():
        path = _safe_relative_path(str(key))
        if path is None:
            return None, _json_error("unsafe_course_path")
        data = _file_bytes(path, value)
        if data is None:
            return None, _json_error("invalid_course_file")
        total += len(data)
        if total > MAX_COURSE_UNPACKED_BYTES:
            return None, _json_error("course_too_large")
        files[path] = data
    if "index.html" not in files and "index.htm" not in files:
        return None, _json_error("need_index_html")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, data in files.items():
            archive.writestr(path, data)
    packed = buffer.getvalue()
    if len(packed) > MAX_COURSE_ZIP_BYTES:
        return None, _json_error("course_too_large")
    return (packed, "course.zip", "application/zip"), ""
