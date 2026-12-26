"""Build and publish learner-compatible encrypted HLS for studio and offline courses."""

from __future__ import annotations

import importlib
import logging
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from services.features.training_center.hls_access import RENDITIONS, hls_prefix, parse_hls_playlist, segment_name_ok
from services.utils.tencent_cos_client import get_object_bytes, head_object, upload_file

logger = logging.getLogger(__name__)
_MAX_PLAYLIST_BYTES = 256 * 1024
_KEY_TAG = '#EXT-X-KEY:METHOD=AES-128,URI="key"'


def ffmpeg_bin() -> Path | None:
    """Prefer the active Python environment, then PATH, then the optional bundled binary."""
    sibling = Path(sys.executable).resolve().parent / "ffmpeg"
    if sibling.is_file():
        return sibling
    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    try:
        return Path(importlib.import_module("imageio_ffmpeg").get_ffmpeg_exe())
    except (ImportError, OSError, RuntimeError):
        return None


def mp4_input(ffmpeg: Path, source: Path) -> list[str]:
    """Only demux a local MP4, with external tracks disabled and bounded decoding."""
    return [
        str(ffmpeg),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-xerror",
        "-max_alloc",
        str(256 * 1024 * 1024),
        "-filter_threads",
        "2",
        "-threads",
        "2",
        "-max_pixels",
        str(4096 * 2160),
        "-max_streams",
        "32",
        "-protocol_whitelist",
        "file",
        "-f",
        "mov",
        "-enable_drefs",
        "0",
        "-i",
        str(source.resolve(strict=True)),
    ]


def _clear_pack_dir(directory: Path) -> bool:
    directory.mkdir(parents=True, exist_ok=True)
    children = list(directory.iterdir())
    for child in children:
        if child.name not in {"index.m3u8", "enc.key", "keyinfo", "_plain"} and not segment_name_ok(child.name):
            logger.error("Refusing to clear unexpected file %s", child)
            return False
    for child in children:
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    return True


def _encoding_options(quality: str, duration_ms: int | None) -> list[str]:
    if not quality and duration_ms is None:
        return ["-c", "copy", "-bsf:v", "h264_mp4toannexb"]
    width, height, bandwidth = RENDITIONS[quality or "720p"]
    peak = bandwidth * 4 // 5
    scale = f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    # Studio uploads require real video and audio. Leave one second to detect
    # overlong inputs instead of silently clipping them to a forged movie header.
    options = ["-map", "0:V:0", "-map", "0:a:0?" if duration_ms is None else "0:a:0"]
    if duration_ms is not None:
        options.extend(["-abort_on", "empty_output_stream", "-t", str(duration_ms / 1000 + 1)])
    # Identical frame cadence and closed GOPs keep every ten-second boundary aligned.
    return [
        *options,
        "-vf",
        f"fps=25,{scale},pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1",
        "-c:v",
        "libx264",
        "-threads:v",
        "4",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "veryfast",
        "-g",
        "250",
        "-sc_threshold",
        "0",
        "-flags",
        "+cgop",
        "-crf",
        "21",
        "-maxrate",
        str(peak),
        "-bufsize",
        str(peak * 2),
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ac",
        "2",
        "-ar",
        "48000",
    ]


def _encrypt_segment(source: Path, dest: Path, key: bytes, sequence: int) -> None:
    """Apply HLS AES-128 with the implicit media sequence IV; keep keys out of process arguments."""
    cipher = Cipher(algorithms.AES(key), modes.CBC(sequence.to_bytes(16, "big")))
    encryptor = cipher.encryptor()
    padder = padding.PKCS7(128).padder()
    with source.open("rb") as raw, dest.open("wb") as encrypted:
        if raw.peek(1)[:1] != b"\x47":
            raise ValueError("Invalid transport stream")
        while chunk := raw.read(256 * 1024):
            encrypted.write(encryptor.update(padder.update(chunk)))
        encrypted.write(encryptor.update(padder.finalize()) + encryptor.finalize())
    source.unlink()


def _encrypt_playlist(plain: Path, directory: Path, duration_ms: int | None) -> None:
    index = plain / "index.m3u8"
    if index.stat().st_size > _MAX_PLAYLIST_BYTES - len(_KEY_TAG) - 1:
        raise ValueError("Playlist too large")
    text = index.read_text(encoding="utf-8").replace("#EXTINF:", f"{_KEY_TAG}\n#EXTINF:", 1)
    parsed = parse_hls_playlist(text)
    if not parsed or not parsed.text.endswith("#EXT-X-ENDLIST\n"):
        raise ValueError("Invalid HLS playlist")
    if duration_ms is not None:
        durations = (line[8:].split(",")[0] for line in parsed.text.splitlines() if line.startswith("#EXTINF:"))
        measured_ms = sum(round(float(duration) * 1000) for duration in durations)
        if abs(measured_ms - duration_ms) > 250:
            raise ValueError("Video does not match movie duration")
    key = os.urandom(16)
    # FFmpeg starts both segment names and the media sequence at zero.
    for sequence, name in enumerate(parsed.starts):
        _encrypt_segment(plain / name, directory / name, key, sequence)
    (directory / "enc.key").write_bytes(key)
    (directory / "index.m3u8").write_text(parsed.text, encoding="utf-8")


def pack_hls(
    source: Path, directory: Path, *, quality: str = "", ffmpeg: Path | None = None, duration_ms: int | None = None
) -> bool:
    """Package 10-second segments. A supplied movie duration enables strict studio transcoding."""
    ffmpeg = ffmpeg or ffmpeg_bin()
    if ffmpeg is None:
        logger.error("FFmpeg is required to pack HLS")
        return False
    try:
        if not _clear_pack_dir(directory):
            return False
        with TemporaryDirectory(dir=directory) as scratch:
            plain = Path(scratch)
            command = [
                *mp4_input(ffmpeg, source),
                *_encoding_options(quality, duration_ms),
                "-f",
                "hls",
                "-hls_time",
                "10",
                "-hls_playlist_type",
                "vod",
                "-hls_segment_filename",
                str(plain / "seg%05d.ts"),
                str(plain / "index.m3u8"),
            ]
            subprocess.run(command, check=True, timeout=3600, stderr=subprocess.DEVNULL)
            _encrypt_playlist(plain, directory, duration_ms)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logger.error("HLS packaging failed: %s", exc)
        return False
    return True


def upload_hls(directory: Path, object_key: str, *, quality: str = "") -> bool:
    """Publish a playlist only after the key and every referenced segment are present."""
    prefix = hls_prefix(object_key, quality)
    if not prefix:
        return False
    playlist = directory / "index.m3u8"
    key_path = directory / "enc.key"
    if not playlist.is_file() or not key_path.is_file() or key_path.stat().st_size != 16:
        logger.error("HLS package is incomplete: %s", directory)
        return False
    parsed = parse_hls_playlist(playlist.read_text(encoding="utf-8"))
    if parsed is None:
        logger.error("HLS playlist was rejected: %s", playlist)
        return False
    jobs = [(key_path, f"{prefix}enc.key", "application/octet-stream")]
    for name in parsed.starts:
        path = directory / name
        if not path.is_file() or not path.stat().st_size:
            logger.error("Missing segment %s", path)
            return False
        jobs.append((path, f"{prefix}{name}", "video/mp2t"))
    jobs.append((playlist, f"{prefix}index.m3u8", "application/vnd.apple.mpegurl"))
    for path, key_name, content_type in jobs:
        if not upload_file(path, key_name, content_type=content_type, log_prefix="[TrainingCenter]"):
            logger.error("Upload failed key=%s", key_name)
            return False
    return True


def content_length(head: dict[str, object] | None) -> int:
    """Read either COS content length spelling, treating malformed values as absent."""
    if not head:
        return 0
    raw = head.get("Content-Length", head.get("ContentLength", 0))
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        return 0
    try:
        return int(raw)
    except ValueError:
        return 0


def verify_hls(
    object_key: str,
    *,
    read: Callable[..., bytes | None] | None = None,
    head: Callable[[str], dict[str, object] | None] | None = None,
) -> bool:
    """Check the live learner playlist, the 16-byte key and the final segment without using cached data."""
    prefix = hls_prefix(object_key)
    if not prefix:
        return False
    read = read or get_object_bytes
    head = head or head_object
    try:
        raw = read(f"{prefix}index.m3u8", max_bytes=_MAX_PLAYLIST_BYTES + 1, log_prefix="[TrainingCenter]")
        if not raw or len(raw) > _MAX_PLAYLIST_BYTES:
            return False
        parsed = parse_hls_playlist(raw.decode("utf-8"))
        if not parsed or content_length(head(f"{prefix}enc.key")) != 16:
            return False
        last_name = next(reversed(parsed.starts))
        return content_length(head(f"{prefix}{last_name}")) > 0
    except (OSError, UnicodeError):
        return False
