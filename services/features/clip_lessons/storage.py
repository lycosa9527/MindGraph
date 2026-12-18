"""Clip video and deck bytes.

Configured hosts store both on the shared COS prefix ``shared/clip-teaching``,
the same way course modules share one folder across dev, test, and production.
A process with no COS credentials falls back to ``static/clip-lessons``.
"""

from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

from services.utils.tencent_cos_client import (
    cos_credentials_configured,
    delete_object,
    generate_presigned_get_url,
    generate_presigned_put_url,
    get_object_bytes,
    head_object,
    upload_bytes,
)

logger = logging.getLogger(__name__)

_KEY = re.compile(r"^clip-lessons/[0-9a-fA-F-]{36}/(deck\.pptx|preview\.pdf)$")
_VIDEO_KEY = re.compile(r"^clip-lessons/[0-9a-fA-F-]{36}/video(?:-[0-9a-f]{32})?\.(mp4|webm|mov|ogg)$")
_VIDEO_TYPES = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".ogg": "video/ogg",
}
_ROOT = Path("static") / "clip-lessons"
SHARED_PREFIX = "shared/clip-teaching"
_GET_TTL = 6 * 60 * 60
_PUT_TTL = 2 * 60 * 60


def lesson_deck_key(lesson_id: str) -> str:
    """Logical key for the uploaded PPTX."""
    return f"clip-lessons/{lesson_id}/deck.pptx"


def lesson_preview_key(lesson_id: str) -> str:
    """Logical key for the converted PDF."""
    return f"clip-lessons/{lesson_id}/preview.pdf"


def lesson_video_key(lesson_id: str, suffix: str) -> str:
    """Logical key for a development-machine video file."""
    ext = suffix if suffix.startswith(".") else f".{suffix}"
    ext = ext.lower()
    if ext not in _VIDEO_TYPES:
        raise ValueError("Invalid clip-lesson video")
    return f"clip-lessons/{lesson_id}/video-{uuid.uuid4().hex}{ext}"


def video_media_type(logical_key: str) -> str:
    """Content type for a stored local video."""
    _assert_key(logical_key)
    media_type = _VIDEO_TYPES.get(Path(logical_key).suffix.lower())
    if media_type is None:
        raise ValueError("Invalid clip-lesson video")
    return media_type


def uses_local_disk() -> bool:
    """True only when this process cannot reach COS. Every configured host shares one folder."""
    return not cos_credentials_configured()


def full_clip_cos_key(logical_key: str) -> str:
    """Bucket key under the shared clip-teaching prefix."""
    _assert_key(logical_key)
    return f"{SHARED_PREFIX}/{logical_key}"


def presign_clip_get(logical_key: str) -> str | None:
    """Short-lived playback URL. The logical key stays out of the browser."""
    return generate_presigned_get_url(full_clip_cos_key(logical_key), expired=_GET_TTL)


def presign_clip_put(logical_key: str, content_type: str) -> str | None:
    """Browser upload URL for one new recording."""
    return generate_presigned_put_url(full_clip_cos_key(logical_key), expired=_PUT_TTL, content_type=content_type)


def clip_object_size(logical_key: str) -> int | None:
    """Byte size on COS, or None when the object is missing."""
    meta = head_object(full_clip_cos_key(logical_key))
    if not meta:
        return None
    raw = meta.get("Content-Length")
    if raw is None:
        raw = meta.get("ContentLength")
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _assert_key(logical_key: str) -> None:
    if _KEY.match(logical_key) or _VIDEO_KEY.match(logical_key):
        return
    raise ValueError("Invalid clip-lesson object key")


def _local_path(logical_key: str) -> Path:
    _assert_key(logical_key)
    path = (_ROOT.parent / logical_key).resolve()
    root = _ROOT.resolve()
    if path != root and root not in path.parents:
        raise ValueError("Invalid clip-lesson object key")
    return path


def write_local_video(logical_key: str, data: bytes) -> None:
    """Stage a new video without touching the committed recording."""
    path = _local_path(logical_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as destination:
        destination.write(data)


def local_video_file(logical_key: str) -> Path:
    """Filesystem path for a development video."""
    return _local_path(logical_key)


def put_object(logical_key: str, data: bytes, content_type: str) -> None:
    """Store bytes on local disk or COS, depending on the machine."""
    if uses_local_disk():
        path = _local_path(logical_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return
    if not cos_credentials_configured():
        raise OSError("Clip lesson COS credentials are not configured")
    uploaded = upload_bytes(
        data,
        full_clip_cos_key(logical_key),
        content_type=content_type,
        log_prefix="[ClipLesson]",
    )
    if not uploaded:
        raise OSError("Failed to upload clip lesson object to COS")


def read_object(logical_key: str) -> bytes | None:
    """Read bytes from the store selected for this machine."""
    if uses_local_disk():
        path = _local_path(logical_key)
        if path.is_file():
            return path.read_bytes()
        return None
    if not cos_credentials_configured():
        return None
    remote = get_object_bytes(full_clip_cos_key(logical_key), log_prefix="[ClipLesson]")
    if remote:
        return remote
    return None


def delete_object_key(logical_key: str) -> None:
    """Remove a private upload. The shared ``video.mp4`` name stays for every organization."""
    if logical_key.endswith("/video.mp4"):
        return
    if uses_local_disk():
        path = _local_path(logical_key)
        if path.is_file():
            path.unlink()
        return
    if not cos_credentials_configured():
        logger.warning("Clip lesson COS delete skipped; credentials are missing key=%s", logical_key)
        return
    delete_object(full_clip_cos_key(logical_key))
