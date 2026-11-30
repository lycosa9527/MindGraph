"""Turn an uploaded soundtrack into a file ASR can read.

The extension sends audio. A plain audio file is renamed. An audio-only
container, such as a Bilibili DASH soundtrack, is converted with ffmpeg.
A file that still contains a picture is refused. LibreOffice is not involved.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

# A 43-minute Bilibili hi-res track is about 96 MiB.
MAX_VIDEO_AUDIO_BYTES = 128 * 1024 * 1024

_AUDIO_FTYP = frozenset({b"M4A ", b"M4B "})
_MPEG_FLAGS = frozenset({0xFB, 0xF3, 0xF2})
_AAC_FLAGS = frozenset({0xF1, 0xF9})
_FFMPEG_ERRORS = (OSError, subprocess.SubprocessError, TimeoutError)


class VideoLessonError(Exception):
    """A video lesson export stopped before a document was written."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def audio_payload_code(size: int) -> str:
    """Return an error code when the upload is empty or over the limit."""
    if size <= 0:
        return "empty_audio"
    if size > MAX_VIDEO_AUDIO_BYTES:
        return "audio_too_large"
    return ""


def media_kind(header: bytes) -> str:
    """Classify the first bytes as audio, a video container, or unknown."""
    sample = header[:64]
    if sample.startswith(b"ID3"):
        return "audio"
    if len(sample) >= 2 and sample[0] == 0xFF and sample[1] in _MPEG_FLAGS | _AAC_FLAGS:
        return "audio"
    if sample.startswith(b"RIFF") and len(sample) >= 12 and sample[8:12] == b"WAVE":
        return "audio"
    if sample.startswith((b"OggS", b"fLaC")):
        return "audio"
    if len(sample) >= 12 and sample[4:8] == b"ftyp":
        if sample[8:12] in _AUDIO_FTYP:
            return "audio"
        return "container"
    if sample.startswith(b"\x1a\x45\xdf\xa3"):
        return "container"
    return "unknown"


def audio_suffix(header: bytes) -> str:
    """File suffix for a header that ``media_kind`` already called audio."""
    sample = header[:64]
    if sample.startswith(b"RIFF"):
        return ".wav"
    if sample.startswith(b"OggS"):
        return ".ogg"
    if sample.startswith(b"fLaC"):
        return ".flac"
    if len(sample) >= 2 and sample[0] == 0xFF and sample[1] in _AAC_FLAGS:
        return ".aac"
    if len(sample) >= 12 and sample[4:8] == b"ftyp":
        return ".m4a"
    return ".mp3"


def ffmpeg_extract_args(ffmpeg: str, source: str, dest: str) -> list[str]:
    """ffmpeg arguments that keep speech and drop the picture."""
    return [
        ffmpeg,
        "-y",
        "-i",
        source,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        "64k",
        "-c:a",
        "aac",
        dest,
    ]


def _picture_present(source: Path) -> bool:
    """True when the file still contains a picture stream."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise VideoLessonError("ffmpeg_required")
    try:
        completed = subprocess.run(
            [ffmpeg, "-hide_banner", "-i", str(source)],
            check=False,
            capture_output=True,
            timeout=30,
        )
    except _FFMPEG_ERRORS as exc:
        logger.warning("[VideoLesson] ffmpeg could not inspect %s: %s", source.name, exc)
        raise VideoLessonError("ffmpeg_failed") from exc
    detail = completed.stderr.decode("utf-8", "replace") if completed.stderr else ""
    return "Video:" in detail


def _extract_container_audio(source: Path, dest: Path) -> None:
    """Write a mono 16 kHz AAC file. Raises when ffmpeg is missing or fails."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise VideoLessonError("ffmpeg_required")
    try:
        completed = subprocess.run(
            ffmpeg_extract_args(ffmpeg, str(source), str(dest)),
            check=False,
            capture_output=True,
            timeout=300,
        )
    except _FFMPEG_ERRORS as exc:
        logger.warning("[VideoLesson] ffmpeg could not run: %s", exc)
        raise VideoLessonError("ffmpeg_failed") from exc
    if completed.returncode != 0 or not dest.is_file() or dest.stat().st_size <= 0:
        detail = completed.stderr[-300:] if completed.stderr else b""
        logger.warning(
            "[VideoLesson] ffmpeg failed code=%s detail=%s",
            completed.returncode,
            detail.decode("utf-8", "replace"),
        )
        raise VideoLessonError("ffmpeg_failed")


def lesson_audio_path(source: Path) -> Path:
    """Return a local audio file for ASR.

    The extension uploads the soundtrack. An audio-only container is converted
    for the recognizer. A file that still contains a picture is refused.
    """
    if not source.is_file():
        raise VideoLessonError("empty_audio")
    with source.open("rb") as handle:
        header = handle.read(64)
    if not header:
        raise VideoLessonError("empty_audio")
    if media_kind(header) == "audio":
        dest = source.with_name(f"lesson{audio_suffix(header)}")
        source.replace(dest)
        return dest
    if _picture_present(source):
        raise VideoLessonError("not_audio")
    dest = source.with_name("lesson.m4a")
    _extract_container_audio(source, dest)
    try:
        source.unlink(missing_ok=True)
    except OSError as exc:
        logger.info("[VideoLesson] source cleanup failed: %s", exc)
    return dest
