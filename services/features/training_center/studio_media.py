"""Synchronous media preparation for an already downloaded, course-scoped studio MP4."""

from __future__ import annotations

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from services.features.training_center.course_cover import cover_object_key, prepare_cover
from services.features.training_center.course_storage import media_course_id
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.hls_publish import ffmpeg_bin, mp4_input, pack_hls, upload_hls, verify_hls
from services.features.training_center.studio_upload import MAX_VIDEO_BYTES
from services.features.training_center.validate import MAX_DURATION_MS
from services.utils.tencent_cos_client import upload_bytes


def _box(handle: BinaryIO, end: int, wanted: bytes) -> int:
    """Seek to a direct child box's payload without reading frames or trusting embedded tag strings."""
    for _ in range(4096):
        start = handle.tell()
        if start + 8 > end:
            break
        header = handle.read(8)
        size = int.from_bytes(header[:4], "big")
        if size == 1:
            size = int.from_bytes(handle.read(8), "big")
        elif size == 0:
            size = end - start
        if not handle.tell() <= start + size <= end:
            break
        if header[4:] == wanted:
            return start + size
        handle.seek(start + size)
    raise RuntimeError("Missing or malformed MP4 movie header")


def video_duration_ms(path: Path) -> int:
    """Read the v0 or v1 movie duration, whether moov precedes or follows mdat."""
    with path.open("rb") as handle:
        movie_end = _box(handle, path.stat().st_size, b"moov")
        header_end = _box(handle, movie_end, b"mvhd")
        header = handle.read(min(header_end - handle.tell(), 32))
    if header[:1] == b"\x00" and len(header) >= 20:
        timescale = int.from_bytes(header[12:16], "big")
        duration = int.from_bytes(header[16:20], "big")
    elif header[:1] == b"\x01" and len(header) >= 32:
        timescale = int.from_bytes(header[20:24], "big")
        duration = int.from_bytes(header[24:32], "big")
    else:
        raise RuntimeError("Invalid MP4 movie header")
    if not timescale or not duration:
        raise RuntimeError("Invalid MP4 movie duration")
    return round(duration * 1000 / timescale)


def _thumbnail(ffmpeg: Path, source: Path, duration_ms: int) -> bytes:
    """Decode a single early video frame, then apply the standard course cover policy."""
    command = [
        *mp4_input(ffmpeg, source),
        "-map",
        "0:V:0",
        "-ss",
        str(min(3, duration_ms / 10_000)),
        "-frames:v",
        "1",
        "-vf",
        "scale=960:540:force_original_aspect_ratio=decrease",
        "-c:v",
        "png",
        "-pix_fmt",
        "rgb24",
        "-threads:v",
        "1",
        "-f",
        "image2pipe",
        "pipe:1",
    ]
    result = subprocess.run(command, check=True, timeout=60, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return prepare_cover(result.stdout)


def prepare_media(source: Path, object_key: str) -> tuple[int, str]:
    """Upload a normalized encrypted stream and WebP cover, leaving the original and catalog untouched."""
    course_id = media_course_id(object_key)
    if not course_id:
        raise TrainingCenterError("media_failed")
    try:
        if source.is_symlink() or not source.is_file() or not 0 < source.stat().st_size <= MAX_VIDEO_BYTES:
            raise ValueError("Expected a local MP4")
        duration_ms = video_duration_ms(source)
        if not 0 < duration_ms <= MAX_DURATION_MS:
            raise ValueError("Invalid lesson duration")
        ffmpeg = ffmpeg_bin()
        if not ffmpeg:
            raise RuntimeError("FFmpeg unavailable")
        thumbnail = _thumbnail(ffmpeg, source, duration_ms)
        thumbnail_key = cover_object_key(course_id, thumbnail)
        with TemporaryDirectory(prefix="mg-studio-hls-") as scratch:
            directory = Path(scratch)
            if not pack_hls(source, directory, ffmpeg=ffmpeg, duration_ms=duration_ms):
                raise RuntimeError("Invalid lesson media")
            if not upload_bytes(thumbnail, thumbnail_key, content_type="image/webp", log_prefix="[TrainingCenter]"):
                raise OSError("Thumbnail upload failed")
            if not upload_hls(directory, object_key) or not verify_hls(object_key):
                raise OSError("HLS publication failed")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, TrainingCenterError) as exc:
        raise TrainingCenterError("media_failed") from exc
    return duration_ms, thumbnail_key
