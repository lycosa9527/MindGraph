"""
Signed CDN addresses for one lesson segment.

The playlist, the decryption key, quizzes, transcripts and the source MP4 stay
on this server. A URL is produced only for a segment object, and only when the
CDN host and Type A key are both set. Leave those unset until the CDN domain
authenticates every file, not only ``.ts``, or the rest of the bucket is public
at that host.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import secrets
import time

logger = logging.getLogger(__name__)

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOST = re.compile(rf"^(?:{_LABEL}\.)+[a-z]{{2,63}}$")
_KEY = re.compile(r"^[A-Za-z0-9]{6,40}$")
_RAND = re.compile(r"^[A-Za-z0-9]{1,100}$")
_SEGMENT = re.compile(
    r"^shared/training-center/lessons/"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/"
    r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}/(?:480p/|720p/|1080p/)?seg[0-9]{5}\.ts$"
)


class _Notice:
    """One warning per process when the CDN settings cannot be used."""

    __slots__ = ("bad_host", "bad_key")

    def __init__(self) -> None:
        self.bad_host = False
        self.bad_key = False


_NOTICE = _Notice()


def media_cdn_host() -> str:
    """Configured playback host, or empty when it is missing or not a hostname."""
    raw = os.getenv("CDN_MEDIA_HOST", "").strip().lower().rstrip(".")
    if not raw:
        return ""
    if _HOST.fullmatch(raw):
        return raw
    if not _NOTICE.bad_host:
        logger.warning("[TrainingCenter] CDN_MEDIA_HOST is not a hostname; segments stay on the server")
        _NOTICE.bad_host = True
    return ""


def media_cdn_key() -> str:
    """Type A key, or empty when it is missing or not 6-40 letters and digits."""
    raw = os.getenv("CDN_MEDIA_AUTH_KEY", "").strip()
    if not raw:
        return ""
    if _KEY.fullmatch(raw):
        return raw
    if not _NOTICE.bad_key:
        logger.warning(
            "[TrainingCenter] CDN_MEDIA_AUTH_KEY must be 6-40 letters or digits; segments stay on the server"
        )
        _NOTICE.bad_key = True
    return ""


def course_cdn_csp_source() -> str:
    """Page-policy origin for segment downloads, or empty while CDN signing is off."""
    host = media_cdn_host()
    if not host or not media_cdn_key():
        return ""
    return f" https://{host}"


def type_a_digest(path: str, timestamp: int, rand: str, key: str) -> str:
    """MD5 of ``path-timestamp-rand-0-key``, the Type A string the CDN recomputes."""
    material = f"{path}-{timestamp}-{rand}-0-{key}"
    return hashlib.md5(material.encode()).hexdigest()


def segment_cdn_url(object_key: str, *, now: int | None = None, rand: str | None = None) -> str | None:
    """A short-lived HTTPS URL for one segment. None keeps the bytes on this server."""
    host = media_cdn_host()
    key = media_cdn_key()
    if not host or not key:
        return None
    parts = object_key.split("/")
    reserved = len(parts) > 4 and parts[4] in {"covers", "asr-audio"}
    if reserved or not _SEGMENT.fullmatch(object_key):
        raise ValueError("Refusing to sign a non-segment object")
    timestamp = int(time.time()) if now is None else now
    token = secrets.token_hex(8) if rand is None else rand
    if timestamp < 0 or not _RAND.fullmatch(token):
        raise ValueError("Invalid Type A timestamp or random token")
    path = f"/{object_key}"
    digest = type_a_digest(path, timestamp, token, key)
    return f"https://{host}{path}?sign={timestamp}-{token}-0-{digest}"
