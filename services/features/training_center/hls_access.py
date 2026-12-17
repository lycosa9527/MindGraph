"""
HLS playback for a shared lesson.

The browser receives a same-origin playlist and key. A segment is streamed
from this server, or redirected to a signed CDN URL when that host is
configured. It never receives the MP4 or a COS address. Buffering a map
destination does not grant access to every earlier segment.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import re
import time
from collections import OrderedDict
from collections.abc import AsyncIterator
from threading import Lock
from typing import Any, Optional

from services.features.training_center.credit import WatchClock, first_gap
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.shared_catalog import object_key_allowed
from services.utils.tencent_cos_client import get_object_bytes, head_object, open_object_stream

FORWARD_WINDOW_MS = 120_000
WINDOW_SLACK_MS = 30_000
_MAX_SEGMENT_MS = 30_000
_SEGMENT_NAME = re.compile(r"seg[0-9]{5}\.ts")
_KEY_TAG = re.compile(r'#EXT-X-KEY:METHOD=AES-128,URI="[^"]+"(,IV=0x[0-9a-fA-F]{1,32})?')
_INTEGER_TAG = re.compile(r"#EXT-X-(?:VERSION|TARGETDURATION|MEDIA-SEQUENCE):[0-9]{1,12}")
_DURATION_TAG = re.compile(r"#EXTINF:([0-9]{1,2}(?:\.[0-9]{1,9})?),.*")
_MAX_PLAYLIST_BYTES = 256 * 1024
_CACHE_SECONDS = 30.0
# Width, height and peak stream bandwidth including AAC and transport overhead.
RENDITIONS = {"480p": (854, 480, 1_800_000), "720p": (1280, 720, 3_600_000), "1080p": (1920, 1080, 7_200_000)}


class HlsPlaylist:
    """Rewritten playlist text and the start time of each segment."""

    __slots__ = ("starts", "text")

    def __init__(self, text: str, starts: dict[str, int]) -> None:
        self.text = text
        self.starts = starts


_PLAYLISTS: OrderedDict[str, tuple[float, HlsPlaylist]] = OrderedDict()
_CACHE_LOCK = Lock()


def hls_prefix(object_key: str, quality: str = "") -> str:
    """Folder of segments for one shared MP4 key. Empty when the key is not ours."""
    key = object_key.strip()
    if not object_key_allowed(key):
        return ""
    if quality and quality not in RENDITIONS:
        raise ValueError("Unknown HLS rendition")
    return f"{key[:-4]}/" + (f"{quality}/" if quality else "")


def master_playlist() -> str:
    """Only advertise the three same-origin playlists produced by the offline publisher."""
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-INDEPENDENT-SEGMENTS"]
    for label, (width, height, bandwidth) in RENDITIONS.items():
        lines.append(f"#EXT-X-STREAM-INF:BANDWIDTH={bandwidth},RESOLUTION={width}x{height}")
        lines.append(f"{label}/index.m3u8")
    return "\n".join(lines) + "\n"


def playback_playlist(object_key: str, quality: str = "") -> str | None:
    """The master is published last; older lessons still serve their original stream."""
    prefix = hls_prefix(object_key, quality)
    if not prefix:
        return None
    if not quality and head_object(f"{prefix}master.m3u8"):
        return master_playlist()
    playlist = load_hls_playlist(prefix)
    return playlist.text if playlist else None


def segment_name_ok(name: str) -> bool:
    """True for a generated segment file name and nothing else."""
    return _SEGMENT_NAME.fullmatch(name) is not None


def within_forward_window(start_ms: int, max_position_ms: int) -> bool:
    """True when this segment begins inside the watched range plus two minutes."""
    if start_ms < 0 or max_position_ms < 0:
        return False
    return start_ms <= max_position_ms + FORWARD_WINDOW_MS + WINDOW_SLACK_MS


def segment_allowed(start_ms: int, clock: WatchClock, duration_ms: int) -> bool:
    """Allow startup, replay and local buffering at the bookmark or return-to-gap target."""
    ranges = clock.watched_ranges
    if ranges is None:
        return within_forward_window(start_ms, clock.max_position_ms)
    if start_ms < 0:
        return False
    anchors = (0, clock.last_position_ms, first_gap(ranges, duration_ms))
    # An approved cue can fall partway through its first segment.
    for anchor in anchors:
        if anchor is not None and start_ms >= anchor - _MAX_SEGMENT_MS and within_forward_window(start_ms, anchor):
            return True
    # A native replay may fetch the next fragment before its seek beat has committed.
    return any(left - _MAX_SEGMENT_MS <= start_ms <= right + _MAX_SEGMENT_MS for left, right in ranges)


def _local_tag(line: str) -> str | None:
    """Emit only the publisher's VOD tags. All URI-bearing output is server-owned."""
    if line in {"#EXT-X-PLAYLIST-TYPE:VOD", "#EXT-X-ENDLIST", "#EXT-X-INDEPENDENT-SEGMENTS"}:
        return line
    if _INTEGER_TAG.fullmatch(line):
        return line
    key = _KEY_TAG.fullmatch(line)
    if key:
        return '#EXT-X-KEY:METHOD=AES-128,URI="key"' + (key[1] or "")
    return None


def parse_hls_playlist(raw: str) -> Optional[HlsPlaylist]:
    """Rebuild the media list and its time index from the same validated segments."""
    starts: dict[str, int] = {}
    source = iter(raw.splitlines())
    if next(source, "").strip() != "#EXTM3U":
        return None
    lines = ["#EXTM3U"]
    clock = 0
    pending_ms: Optional[int] = None
    saw_key = False
    for raw_line in source:
        line = raw_line.strip()
        if not line:
            continue
        if lines[-1] == "#EXT-X-ENDLIST":
            return None
        if line.startswith("#EXTINF:"):
            duration = _DURATION_TAG.fullmatch(line)
            if not duration or pending_ms is not None or not saw_key:
                return None
            pending_ms = round(float(duration[1]) * 1000)
            if not 0 < pending_ms <= _MAX_SEGMENT_MS:
                return None
            lines.append(f"#EXTINF:{duration[1]},")
            continue
        if line.startswith("#"):
            tag = _local_tag(line)
            if not tag or pending_ms is not None:
                return None
            saw_key = saw_key or tag.startswith("#EXT-X-KEY:")
            lines.append(tag)
            continue
        name = line.rsplit("/", 1)[-1]
        if pending_ms is None or not segment_name_ok(name) or name in starts:
            return None
        starts[name] = clock
        clock += pending_ms
        pending_ms = None
        lines.append(name)
    if not starts or pending_ms is not None:
        return None
    return HlsPlaylist("\n".join(lines) + "\n", starts)


def load_hls_playlist(prefix: str) -> Optional[HlsPlaylist]:
    """The shared index, rewritten for this server."""
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _PLAYLISTS.get(prefix)
        if cached and now - cached[0] < _CACHE_SECONDS:
            _PLAYLISTS.move_to_end(prefix)
            return cached[1]
    raw = get_object_bytes(f"{prefix}index.m3u8", max_bytes=_MAX_PLAYLIST_BYTES + 1, log_prefix="[TrainingCenter]")
    if not raw or len(raw) > _MAX_PLAYLIST_BYTES:
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        return None
    parsed = parse_hls_playlist(text)
    if parsed is None:
        return None
    with _CACHE_LOCK:
        _PLAYLISTS[prefix] = (now, parsed)
        _PLAYLISTS.move_to_end(prefix)
        if len(_PLAYLISTS) > 64:
            _PLAYLISTS.popitem(last=False)
    return parsed


def read_hls_key(prefix: str) -> Optional[bytes]:
    """The AES-128 key. Callers must already have checked the login."""
    raw = get_object_bytes(f"{prefix}enc.key", max_bytes=64, log_prefix="[TrainingCenter]")
    if raw is None or len(raw) != 16:
        return None
    return raw


def open_hls_segment(prefix: str, name: str) -> Optional[Any]:
    """A readable body for one segment. The caller closes it."""
    if not segment_name_ok(name):
        return None
    return open_object_stream(f"{prefix}{name}", log_prefix="[TrainingCenter]")


async def open_segment_body(object_key: str) -> Any:
    """A readable body for a segment key this server already authorized."""
    folder, _, name = object_key.rpartition("/")
    handle = await asyncio.to_thread(open_hls_segment, f"{folder}/", name)
    if handle is None:
        raise TrainingCenterError("no_video")
    return handle


async def iter_hls_body(handle: Any) -> AsyncIterator[bytes]:
    """Yield one segment and close the COS body even when the client leaves."""
    try:
        while True:
            try:
                chunk = await asyncio.to_thread(handle.read, 65_536)
            except (OSError, ValueError):
                break
            if isinstance(chunk, bytes) and chunk:
                yield chunk
                continue
            if isinstance(chunk, bytearray) and chunk:
                yield bytes(chunk)
                continue
            break
    finally:
        try:
            await asyncio.to_thread(handle.close)
        except (OSError, ValueError):
            pass
