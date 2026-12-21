"""Load markdown images that a MindMate Word export can embed."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import socket
from pathlib import Path
from urllib.parse import urlsplit

import aiofiles
import httpx2

from services.diagram.temp_image_storage import (
    hydrate_diagram_preview_png,
    hydrate_dingtalk_temp_png,
    is_safe_diagram_preview_filename,
    is_safe_dingtalk_temp_filename,
)
from services.utils.error_types import FILE_IO_ERRORS

logger = logging.getLogger(__name__)

_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_TEMP_PNG_RE = re.compile(
    r"(dingtalk_[a-f0-9]{8}_\d+\.png|diagram_[a-f0-9]{32}\.png)",
    re.IGNORECASE,
)
_MAX_IMAGES = 20
_MAX_IMAGE_BYTES = 8 * 1024 * 1024
_FETCH_TIMEOUT = httpx2.Timeout(8.0, connect=4.0)
_IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/jpg", "image/gif", "image/webp"})
_HTTP_ERRORS = (httpx2.HTTPError, OSError, TimeoutError, ValueError)


def markdown_image_urls(markdown: str) -> list[str]:
    """Unique image targets in document order, capped for one Word file."""
    found: list[str] = []
    seen: set[str] = set()
    for match in _IMAGE_RE.finditer(markdown or ""):
        url = match.group(1).strip()
        if not url or url in seen:
            continue
        seen.add(url)
        found.append(url)
        if len(found) >= _MAX_IMAGES:
            break
    return found


async def load_reply_markdown_images(markdown: str) -> dict[str, bytes]:
    """Return image bytes keyed by the markdown URL. Missing files are omitted."""
    loaded: dict[str, bytes] = {}
    for url in markdown_image_urls(markdown):
        data = await _load_one(url)
        if data:
            loaded[url] = data
    return loaded


async def _load_one(url: str) -> bytes | None:
    preview = await _load_preview_png(url)
    if preview:
        return preview
    return await _fetch_public_image(url)


async def _load_preview_png(url: str) -> bytes | None:
    match = _TEMP_PNG_RE.search(url)
    if match is None:
        return None
    filename = match.group(1)
    path: Path | None
    if is_safe_dingtalk_temp_filename(filename):
        path = await hydrate_dingtalk_temp_png(filename)
    elif is_safe_diagram_preview_filename(filename):
        path = await hydrate_diagram_preview_png(filename)
    else:
        return None
    if path is None:
        return None
    return await _read_image_file(path)


async def _read_image_file(path: Path) -> bytes | None:
    try:
        async with aiofiles.open(path, "rb") as handle:
            data = await handle.read(_MAX_IMAGE_BYTES + 1)
    except FILE_IO_ERRORS:
        logger.warning("[ReplyDocx] preview_read_failed path=%s", path, exc_info=True)
        return None
    if not data or len(data) > _MAX_IMAGE_BYTES:
        return None
    return data


async def _fetch_public_image(url: str) -> bytes | None:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return None
    if not await asyncio.to_thread(_host_is_public, parts.hostname):
        return None
    try:
        async with httpx2.AsyncClient(timeout=_FETCH_TIMEOUT, follow_redirects=False) as client:
            response = await client.get(url)
    except _HTTP_ERRORS:
        logger.warning("[ReplyDocx] image_fetch_failed url=%s", url, exc_info=True)
        return None
    if response.status_code != 200:
        return None
    content_type = (response.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if content_type not in _IMAGE_TYPES:
        return None
    data = response.content
    if not data or len(data) > _MAX_IMAGE_BYTES:
        return None
    return data


def _host_is_public(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        raw_ip = info[4][0]
        try:
            address = ipaddress.ip_address(raw_ip)
        except ValueError:
            return False
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_multicast
            or address.is_unspecified
        ):
            return False
    return True
