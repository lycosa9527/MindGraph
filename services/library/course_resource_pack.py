"""Validate and unpack WorkBuddy HTML course uploads.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import io
import lzma
import re
import zipfile
import zlib
from pathlib import PurePosixPath

MAX_COURSE_ZIP_BYTES = 50 * 1024 * 1024
MAX_COURSE_UNPACKED_BYTES = 80 * 1024 * 1024
MAX_COURSE_FILES = 400
MAX_COURSE_TITLE = 200
MAX_COURSE_RESOURCES_PER_USER = 200

ALLOWED_COURSE_SUFFIXES = frozenset(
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
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
        ".ico",
        ".woff",
        ".woff2",
        ".ttf",
        ".mp3",
        ".mp4",
        ".webm",
        ".wasm",
        ".sqlite",
        ".db",
    }
)

BLOCKED_COURSE_SUFFIXES = frozenset(
    {
        ".exe",
        ".dll",
        ".bat",
        ".cmd",
        ".sh",
        ".bash",
        ".ps1",
        ".php",
        ".py",
        ".rb",
        ".pl",
        ".cgi",
        ".asp",
        ".aspx",
        ".jsp",
        ".jar",
        ".apk",
        ".msi",
        ".com",
        ".scr",
        ".vbs",
        ".wsf",
        ".hta",
    }
)

_SAFE_NAME = re.compile(r"[^\w\-.\u4e00-\u9fff]+", re.UNICODE)
_HTML_HINT = re.compile(rb"<(?:!doctype\s+html|html|head|body|div|script)\b", re.IGNORECASE)

_MIME_BY_SUFFIX = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".map": "application/json",
    ".txt": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".mp3": "audio/mpeg",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".wasm": "application/wasm",
    ".sqlite": "application/vnd.sqlite3",
    ".db": "application/vnd.sqlite3",
}


class CoursePackError(ValueError):
    """Upload is not a usable course site."""


def mime_type_for_course_path(path: str) -> str:
    """Return the Content-Type for a stored course file."""
    suffix = PurePosixPath(path).suffix.lower()
    return _MIME_BY_SUFFIX.get(suffix, "application/octet-stream")


def sanitize_course_filename(name: str) -> str:
    """Keep a stored upload filename."""
    stem = (name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    cleaned = _SAFE_NAME.sub("-", stem).strip("-.")[:120]
    return cleaned or "course.html"


def sanitize_course_title(title: str, filename: str) -> str:
    """Prefer the given title, otherwise the filename stem."""
    cleaned = title.strip() or filename.rsplit(".", 1)[0].strip()
    return (cleaned or "course")[:MAX_COURSE_TITLE]


def looks_like_html(payload: bytes) -> bool:
    """True when the bytes look like an HTML document."""
    sample = payload[:4096].lstrip()
    return bool(_HTML_HINT.search(sample))


def _safe_member_path(raw: str) -> str | None:
    """Return a relative posix path, or None when the member is unsafe."""
    text = (raw or "").replace("\\", "/").strip()
    if not text or text.endswith("/"):
        return None
    if text.startswith("/") or text.startswith("../") or "/../" in f"/{text}/":
        return None
    path = PurePosixPath(text)
    if path.is_absolute() or ".." in path.parts:
        return None
    if any(part in {"", ".", ".."} for part in path.parts):
        return None
    return path.as_posix()


def _strip_single_root(paths: list[str]) -> dict[str, str]:
    """Drop one shared top-level folder when every file sits under it."""
    if not paths:
        return {}
    first_parts = {path.split("/", 1)[0] for path in paths}
    if len(first_parts) != 1:
        return {path: path for path in paths}
    root = next(iter(first_parts))
    if all("/" not in path for path in paths):
        return {path: path for path in paths}
    stripped: dict[str, str] = {}
    for path in paths:
        if path == root:
            continue
        if not path.startswith(f"{root}/"):
            return {item: item for item in paths}
        stripped[path] = path[len(root) + 1 :]
    return stripped or {path: path for path in paths}


def unpack_course_html(payload: bytes, filename: str) -> dict[str, bytes]:
    """Treat a single HTML upload as a one-file site."""
    lowered = filename.lower()
    if not (lowered.endswith(".html") or lowered.endswith(".htm")):
        raise CoursePackError("Course upload must be HTML or ZIP")
    if not payload:
        raise CoursePackError("Course file is empty")
    if not looks_like_html(payload):
        raise CoursePackError("Course file is not HTML")
    return {"index.html": payload}


_ZIP_READ_CHUNK = 1024 * 1024


def _read_zip_member(archive: zipfile.ZipFile, info: zipfile.ZipInfo, remaining: int) -> bytes:
    """Read one zip member without expanding past the remaining byte budget."""
    declared = int(info.file_size)
    if remaining <= 0 or declared < 0 or declared > remaining:
        raise CoursePackError("Course zip is too large")
    chunks: list[bytes] = []
    total = 0
    with archive.open(info, "r") as handle:
        while True:
            chunk = handle.read(_ZIP_READ_CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if total > remaining:
                raise CoursePackError("Course zip is too large")
            chunks.append(chunk)
    return b"".join(chunks)


def unpack_course_zip(payload: bytes) -> dict[str, bytes]:
    """Unpack a course zip into relative paths mapped to file bytes."""
    if not payload:
        raise CoursePackError("Course file is empty")
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except (zipfile.BadZipFile, UnicodeDecodeError, NotImplementedError) as exc:
        raise CoursePackError("Course zip is invalid") from exc
    members: dict[str, zipfile.ZipInfo] = {}
    with archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            relative = _safe_member_path(info.filename)
            if relative is None:
                raise CoursePackError("Course zip contains an unsafe path")
            suffix = PurePosixPath(relative).suffix.lower()
            if suffix == ".zip":
                raise CoursePackError("Course zip cannot contain another zip")
            if suffix in BLOCKED_COURSE_SUFFIXES:
                raise CoursePackError("Course zip contains a blocked file type")
            if suffix not in ALLOWED_COURSE_SUFFIXES:
                continue
            if relative in members:
                raise CoursePackError("Course zip has duplicate paths")
            members[relative] = info
        if not members:
            raise CoursePackError("Course zip is empty")
        if len(members) > MAX_COURSE_FILES:
            raise CoursePackError("Course zip has too many files")
        mapping = _strip_single_root(list(members))
        files: dict[str, bytes] = {}
        total = 0
        for original, stored in mapping.items():
            try:
                data = _read_zip_member(archive, members[original], MAX_COURSE_UNPACKED_BYTES - total)
            except (RuntimeError, zipfile.BadZipFile, OSError, EOFError, zlib.error, lzma.LZMAError) as exc:
                raise CoursePackError("Course zip is invalid") from exc
            total += len(data)
            files[stored] = data
    if "index.html" not in files and "index.htm" not in files:
        raise CoursePackError("Course zip must contain index.html")
    if "index.html" not in files and "index.htm" in files:
        files["index.html"] = files.pop("index.htm")
    if not looks_like_html(files["index.html"]):
        raise CoursePackError("Course index.html is not HTML")
    return files


def unpack_course_upload(payload: bytes, filename: str) -> dict[str, bytes]:
    """Unpack a zip or single HTML upload into a course site."""
    lowered = (filename or "").lower()
    if lowered.endswith(".zip") or payload.startswith(b"PK"):
        if len(payload) > MAX_COURSE_ZIP_BYTES:
            raise CoursePackError("Course zip is too large")
        return unpack_course_zip(payload)
    if len(payload) > MAX_COURSE_ZIP_BYTES:
        raise CoursePackError("Course file is too large")
    return unpack_course_html(payload, filename)
