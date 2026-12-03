"""Per-slide look: hidden in the slideshow, page background colour or picture."""

from __future__ import annotations

import re
import uuid
from typing import Any, Callable, Optional

_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def optional_hidden(value: object) -> bool:
    """A hidden slide stays in the builder but is skipped when the course plays."""
    return value is True


def _clean_color(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text.lower() if _HEX_COLOR.match(text) else None


def _clean_asset_id(value: object) -> Optional[str]:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return str(uuid.UUID(text))
    except ValueError as exc:
        raise ValueError("Invalid background asset_id") from exc


def clean_slide_background(value: object) -> Optional[dict[str, str]]:
    """Keep a hex colour and/or an uploaded picture id. Empty means a white page."""
    if not isinstance(value, dict):
        return None
    color = _clean_color(value.get("color"))
    asset_id = _clean_asset_id(value.get("asset_id"))
    body: dict[str, str] = {}
    if color:
        body["color"] = color
    if asset_id:
        body["asset_id"] = asset_id
    return body or None


def background_with_url(
    value: object,
    resolve_url: Callable[[str], Optional[str]],
) -> Optional[dict[str, Any]]:
    """Background for the builder and players, with the picture's playback URL."""
    if not isinstance(value, dict):
        return None
    color = _clean_color(value.get("color"))
    raw_id = str(value.get("asset_id") or "").strip()
    body: dict[str, Any] = {}
    if color:
        body["color"] = color
    if raw_id:
        url = resolve_url(raw_id)
        if url:
            body["asset_id"] = raw_id
            body["image_url"] = url
    return body or None


def snapshot_background(value: object) -> Optional[dict[str, Any]]:
    """Background already carrying its URL, trimmed for the live session."""
    if not isinstance(value, dict):
        return None
    body: dict[str, Any] = {}
    color = _clean_color(value.get("color"))
    if color:
        body["color"] = color
    url = value.get("image_url")
    if isinstance(url, str) and url:
        body["image_url"] = url
    return body or None
