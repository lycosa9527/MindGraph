"""Render and store the edited soundtrack, exposing only a short-lived URL to file ASR."""

from __future__ import annotations

import asyncio
import shutil
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from services.features.clip_lessons import storage
from services.features.clip_lessons.rules import MAX_INT
from services.features.vod.catalog import require_vod_credentials
from services.features.vod.vod_api import describe_media_infos, parse_media_info_set
from services.knowledge.audio_hosting import publish_audio, revoke_audio
from services.utils import tencent_cos_client as cos

_MAX_AUDIO_BYTES = 128 * 1024 * 1024
_AUDIO_TTL = 3600
_SAMPLES_PER_MS = 16
type AudioRanges = tuple[tuple[int, int | None], ...]


async def _vod_url(file_id: str) -> str:
    response = await describe_media_infos(require_vod_credentials(), [file_id])
    for item in parse_media_info_set(response):
        basic = item.get("BasicInfo")
        if item.get("FileId") != file_id or not isinstance(basic, dict) or basic.get("Status") != "Normal":
            continue
        url = basic.get("MediaUrl")
        if isinstance(url, str) and urlsplit(url).scheme in ("http", "https"):
            return urlsplit(url)._replace(scheme="https").geturl()
    raise ValueError("VOD recording unavailable")


async def video_source(video_key: str | None, file_id: str | None) -> str:
    """Resolve a server-authorized recording without exposing its URL to analysis clients."""
    if video_key:
        storage.video_media_type(video_key)
        if storage.uses_local_disk():
            path = storage.local_video_file(video_key)
            if not path.is_file():
                raise ValueError("Missing local recording")
            return str(path)
        url = await asyncio.to_thread(storage.presign_clip_get, video_key)
        if url and url.startswith("https://"):
            return url
    elif file_id:
        return await _vod_url(file_id)
    raise ValueError("Missing recording")


def _audio_graph(ranges: AudioRanges) -> str:
    """Trim on a single source clock, then concatenate rebased occurrences in playback order."""
    if not ranges:
        raise ValueError("Empty sequence")
    count = len(ranges)
    inputs = "".join(f"[in{i}]" for i in range(count))
    graph = [f"[0:a:0]aresample=16000:async=1:first_pts=0,aformat=channel_layouts=mono,asplit={count}{inputs}"]
    for i, (start, end) in enumerate(ranges):
        if start < 0 or (end is not None and end <= start):
            raise ValueError("Invalid audio range")
        trim = f"atrim=start_sample={start * _SAMPLES_PER_MS}"
        if end is not None:
            # Preserve silent tails when the audio stream ends before the video.
            trim += f":end_sample={end * _SAMPLES_PER_MS},apad=whole_len={(end - start) * _SAMPLES_PER_MS}"
        graph.append(f"[in{i}]{trim},asetpts=N/SR/TB[cut{i}]")
    cuts = "".join(f"[cut{i}]" for i in range(count))
    graph.append(f"{cuts}concat=n={count}:v=0:a=1[out]")
    return ";".join(graph)


async def _duration_ms(ffmpeg: str, source_args: list[str]) -> int:
    """Audio EOF may precede video EOF; use the container clock for subsequent occurrences."""
    sibling = Path(ffmpeg).with_name("ffprobe")
    probe = str(sibling) if sibling.is_file() else shutil.which("ffprobe")
    if not probe:
        raise RuntimeError("ffprobe required for non-final open ranges")
    process = await asyncio.create_subprocess_exec(
        probe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "csv=p=0",
        *source_args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(60):
            data, _ = await process.communicate()
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    duration = float(data) * 1000
    if process.returncode or not 0 < duration <= MAX_INT:
        raise ValueError("Recording duration unavailable")
    return round(duration)


def ffmpeg_binary() -> str:
    """Locate the same decoder for draft speech detection and final transcription."""
    sibling = Path(sys.executable).resolve().with_name("ffmpeg")
    ffmpeg = str(sibling) if sibling.is_file() else shutil.which("ffmpeg")
    if not ffmpeg:
        bundled = Path(sys.prefix).glob("lib/python*/site-packages/imageio_ffmpeg/binaries/ffmpeg-*")
        binary = next((path for path in bundled if path.is_file()), None)
        if not binary:
            raise RuntimeError("ffmpeg unavailable")
        ffmpeg = str(binary)
    return ffmpeg


def media_input(source: str) -> list[str]:
    """Restrict demuxers to supported video formats. In particular never follow playlists."""
    return [
        "-protocol_whitelist",
        "https,tls,tcp" if source.startswith("https://") else "file",
        "-format_whitelist",
        "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,ogg",
        "-i",
        source,
    ]


async def _extract(source: str, output: Path, ranges: AudioRanges) -> None:
    ffmpeg = ffmpeg_binary()
    source_args = media_input(source)
    if any(end is None for _, end in ranges[:-1]):
        duration = await _duration_ms(ffmpeg, source_args)
        ranges = tuple(
            (start, min(end, duration) if end is not None else duration) for start, end in ranges if start < duration
        )
    process = await asyncio.create_subprocess_exec(
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        *source_args,
        "-filter_complex_threads",
        "1",
        "-filter_complex",
        _audio_graph(ranges),
        "-map",
        "[out]",
        "-map_metadata",
        "-1",
        "-map_chapters",
        "-1",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "64k",
        "-threads",
        "1",
        "-fs",
        str(_MAX_AUDIO_BYTES),
        str(output),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(1800):
            code = await process.wait()
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if code or not output.is_file() or not 0 < output.stat().st_size < _MAX_AUDIO_BYTES:
        raise ValueError("Recording audio unavailable or oversized")


@asynccontextmanager
async def _render_audio(video_key: str | None, file_id: str | None, ranges: AudioRanges) -> AsyncIterator[Path]:
    source = await video_source(video_key, file_id)
    with TemporaryDirectory(prefix="clip-asr-") as directory:
        audio = Path(directory) / "audio.mp3"
        await _extract(source, audio, ranges)
        yield audio


@asynccontextmanager
async def staged_audio(
    video_key: str | None, file_id: str | None, output_prefix: str, ranges: AudioRanges
) -> AsyncIterator[str]:
    """Reuse the exact cut on COS; only local development needs a temporary audio host."""
    if storage.uses_local_disk():
        async with _render_audio(video_key, file_id, ranges) as audio:
            token, url = await asyncio.to_thread(publish_audio, str(audio), _AUDIO_TTL)
            try:
                yield url
            finally:
                await asyncio.to_thread(revoke_audio, token)
        return

    key = cos.cos_object_key(f"{output_prefix}/audio.mp3")
    if not await asyncio.to_thread(cos.object_exists, key):
        async with _render_audio(video_key, file_id, ranges) as audio:
            if not await asyncio.to_thread(cos.upload_file, audio, key, content_type="audio/mpeg", acl="private"):
                raise OSError("Audio upload failed")
    url = await asyncio.to_thread(cos.generate_presigned_get_url, key, expired=_AUDIO_TTL)
    if not url or not url.startswith("https://"):
        raise OSError("Audio signing failed")
    yield url
