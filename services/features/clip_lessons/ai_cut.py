"""Local editor audio: waveform peaks and optional voice detection, independent of ASR."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import anyio
import httpx2
import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.vod import VodMedia
from services.features.clip_lessons import storage
from services.features.clip_lessons.analysis_media import ffmpeg_binary, media_input, video_source
from services.features.clip_lessons.classroom_audio import FRAME_BYTES, FRAME_MS, ClassroomAudio, Gap
from services.features.clip_lessons.errors import ClipLessonError
from services.features.clip_lessons.lessons import check_source, get_visible_lesson
from services.features.vod.catalog import VodCatalogError
from services.features.vod.vod_api import TencentVodApiError
from services.utils import tencent_cos_client as cos
from utils.db.rls_context import RlsContext, scoped_rls_context

try:
    from silero_vad_lite import SileroVAD
except ImportError:
    SileroVAD = None

logger = logging.getLogger(__name__)
_BATCH_BYTES = FRAME_BYTES * 32
_MIN_GAP_MS = 5000
_MAX_MS = 6 * 3600 * 1000
_SCANS = asyncio.Semaphore(2)
_WAVEFORMS = asyncio.Semaphore(2)
_PEAK_MS = 16
_SAMPLES_PER_PEAK = 16 * _PEAK_MS
_MEDIA_ERRORS = (OSError, RuntimeError, ValueError, httpx2.HTTPError, VodCatalogError, TencentVodApiError)


@dataclass(frozen=True, slots=True)
class Recording:
    """A version-pinned recording resolved before releasing the lesson transaction."""

    version: int
    video_key: str | None
    file_id: str | None
    organization_id: int | None = None
    lesson_id: str | None = None

    def output_key(self, filename: str) -> str | None:
        """Scope derived artifacts to the authorized lesson, source and algorithm version."""
        if not self.lesson_id or not self.organization_id or storage.uses_local_disk():
            return None
        source = hashlib.sha256(json.dumps([self.video_key, self.file_id, self.version]).encode()).hexdigest()
        return cos.cos_object_key(
            f"clip-teaching/outputs/{self.organization_id}/{self.lesson_id}/recording/{source}/{filename}"
        )


class _OutputError(OSError):
    """The configured object store is unavailable."""


async def _read_output(key: str | None, limit: int) -> bytes | None:
    if not key:
        return None
    data = await asyncio.to_thread(cos.get_object_bytes, key, max_bytes=limit + 1, raise_on_error=True)
    return data if data and len(data) <= limit else None


async def _save_output(key: str | None, data: bytes, content_type: str) -> None:
    if not key:
        return
    try:
        uploaded = await asyncio.to_thread(cos.upload_bytes, data, key, content_type=content_type, acl="private")
    except OSError as exc:
        raise _OutputError from exc
    if not uploaded:
        raise _OutputError("Clip audio output upload failed")


# Only derived envelopes are cached, after each request has passed lesson access checks.
_PEAK_CACHE: OrderedDict[Recording, bytes] = OrderedDict()


async def scan_recording(db: AsyncSession, user: User, lesson_id: str, version: int) -> Recording:
    """Allow the same viewers as playback, without saving, finishing or claiming a job."""
    lesson = await get_visible_lesson(db, user, lesson_id)
    check_source(lesson, version)
    if lesson.local_video_key:
        return Recording(version, lesson.local_video_key, None, lesson.organization_id, lesson.id)
    if lesson.vod_media_id:
        async with scoped_rls_context(db, RlsContext.system_bootstrap()):
            file_id = await db.scalar(
                select(VodMedia.file_id).where(
                    VodMedia.id == lesson.vod_media_id, VodMedia.organization_id == lesson.organization_id
                )
            )
        if file_id:
            return Recording(version, None, file_id, lesson.organization_id, lesson.id)
    raise ClipLessonError("video_missing", 409)


@dataclass(slots=True)
class SpeechGaps:
    """Keep only long non-speech intervals. Short replies should interrupt a proposed cut."""

    elapsed: int = 0
    last_voice: int = 0
    consecutive: int = 0
    gaps: list[Gap] = field(default_factory=list)
    audio: ClassroomAudio = field(default_factory=ClassroomAudio)

    def _gap(self, end: int) -> None:
        if end - self.last_voice >= _MIN_GAP_MS:
            self.gaps.append({"start_ms": self.last_voice, "end_ms": end})

    def observe(self, probability: float) -> None:
        """Accept strong speech immediately, or two consecutive softer frames."""
        self.elapsed += FRAME_MS
        self.consecutive = self.consecutive + 1 if probability >= 0.35 else 0
        if probability >= 0.75 or self.consecutive >= 2:
            self._gap(self.elapsed - self.consecutive * FRAME_MS)
            self.last_voice = self.elapsed

    def consume(self, predict: Callable[[bytes], float], data: bytes) -> None:
        """Run recurrent inference in order, in batches off the event loop."""
        data += bytes(-len(data) % FRAME_BYTES)
        scores = [predict(data[i : i + FRAME_BYTES]) for i in range(0, len(data), FRAME_BYTES)]
        for score in scores:
            self.observe(score)
        self.audio.append(data, scores)

    def finish(self, version: int) -> dict[str, object]:
        """Never suggest removing an entire recording when no speech could be confirmed."""
        if self.last_voice:
            self._gap(self.elapsed)
        result: dict[str, object] = {"source_version": version, "has_speech": bool(self.last_voice), "gaps": self.gaps}
        if self.last_voice and self.audio.levels:
            result.update(self.audio.classify(self.gaps))
        return result


async def _decode(source: str) -> asyncio.subprocess.Process:
    return await asyncio.create_subprocess_exec(
        ffmpeg_binary(),
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        *media_input(source),
        "-map",
        "0:a:0",
        "-af",
        "aresample=16000:async=1:first_pts=0",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "f32le",
        "pipe:1",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )


@asynccontextmanager
async def _pcm(recording: Recording) -> AsyncIterator[asyncio.StreamReader]:
    source = await video_source(recording.video_key, recording.file_id)
    process = await _decode(source)
    try:
        if not process.stdout:
            raise RuntimeError("Missing audio pipe")
        yield process.stdout
        if await process.wait():
            raise ValueError("Audio decode failed")
    finally:
        if process.returncode is None:
            with anyio.CancelScope(shield=True):
                process.kill()
                await process.communicate()


async def _frames(stream: asyncio.StreamReader, size: int = _BATCH_BYTES) -> AsyncIterator[bytes]:
    while True:
        try:
            yield await stream.readexactly(size)
        except asyncio.IncompleteReadError as exc:
            if exc.partial:
                yield exc.partial
            break


def waveform_peaks(data: bytes) -> bytes:
    """Summarize each 16 ms of mono float PCM as one byte; preserve short transients."""
    samples = np.frombuffer(data, dtype="<f4")
    padding = -samples.size % _SAMPLES_PER_PEAK
    if padding:
        samples = np.pad(samples, (0, padding))
    peaks = np.abs(samples.reshape(-1, _SAMPLES_PER_PEAK)).max(axis=1)
    # Square-root compression keeps quiet classroom speech visible at a small track height.
    return np.rint(np.sqrt(np.minimum(peaks, 1.0)) * 255).astype(np.uint8).tobytes()


def _wave_event(peaks: bytes, *, complete: bool = False) -> str:
    encoded = base64.b64encode(peaks).decode("ascii")
    return json.dumps({"step_ms": _PEAK_MS, "peaks": encoded, "complete": complete}) + "\n"


async def waveform_events(recording: Recording) -> AsyncIterator[str]:
    """Stream the envelope progressively. Never send the audio or invoke the speech model."""
    key = recording.output_key("waveform-16ms-v1.bin")
    cached = _PEAK_CACHE.get(recording)
    if cached is not None:
        _PEAK_CACHE.move_to_end(recording)
        yield _wave_event(cached, complete=True)
        return
    peaks = bytearray()
    try:
        stored = await _read_output(key, _MAX_MS // _PEAK_MS + 32)
        if stored and len(stored) > 32 and hashlib.sha256(stored[32:]).digest() == stored[:32]:
            _cache_waveform(recording, stored[32:])
            yield _wave_event(stored[32:], complete=True)
            return
        async with asyncio.timeout(30):
            await _WAVEFORMS.acquire()
        try:
            async with asyncio.timeout(1800), _pcm(recording) as stream:
                async for data in _frames(stream, _BATCH_BYTES * 16):
                    chunk = waveform_peaks(data)
                    peaks.extend(chunk)
                    if len(peaks) * _PEAK_MS > _MAX_MS:
                        raise ValueError("Recording too long")
                    yield _wave_event(chunk)
            if not peaks:
                raise ValueError("Empty audio track")
            await _save_output(key, hashlib.sha256(peaks).digest() + peaks, "application/octet-stream")
        finally:
            _WAVEFORMS.release()
    except _MEDIA_ERRORS as exc:
        logger.warning("Clip waveform unavailable: %s", type(exc).__name__)
        yield '{"error":"waveform_failed"}\n'
        return
    _cache_waveform(recording, bytes(peaks))
    yield _wave_event(b"", complete=True)


def _cache_waveform(recording: Recording, peaks: bytes) -> None:
    _PEAK_CACHE[recording] = peaks
    if len(_PEAK_CACHE) > 12:
        _PEAK_CACHE.popitem(last=False)


async def scan_events(recording: Recording) -> AsyncIterator[str]:
    """Stream progress as NDJSON, keeping audio in a bounded pipe and never publishing it."""
    key = recording.output_key("classroom-v1.json")
    try:
        cached = await _read_output(key, 8 * 1024 * 1024)
        if cached:
            result = json.loads(cached)
            if isinstance(result, dict) and result.get("source_version") == recording.version and "gaps" in result:
                yield json.dumps(result) + "\n"
                return
    except ValueError:
        logger.warning("Ignoring incomplete classroom analysis")
    except OSError:
        yield '{"error":"storage_failed"}\n'
        return
    if not SileroVAD:
        yield '{"error":"unavailable"}\n'
        return
    if _SCANS.locked():
        yield '{"error":"busy"}\n'
        return
    async with _SCANS:
        try:
            yield '{"scanned_ms":0}\n'
            async with asyncio.timeout(1800), _pcm(recording) as stream:
                detector = await asyncio.to_thread(SileroVAD, 16000)
                gaps = SpeechGaps()
                async for data in _frames(stream):
                    await asyncio.to_thread(gaps.consume, detector.process, data)
                    if gaps.elapsed > _MAX_MS:
                        raise ValueError("Recording too long")
                    if gaps.elapsed % 10240 == 0:
                        yield json.dumps({"scanned_ms": gaps.elapsed}) + "\n"
            if not gaps.elapsed:
                raise ValueError("No decodable audio")
            payload = json.dumps(await asyncio.to_thread(gaps.finish, recording.version))
            await _save_output(key, payload.encode(), "application/json")
            yield payload + "\n"
        except _OutputError:
            yield '{"error":"storage_failed"}\n'
        except _MEDIA_ERRORS as exc:
            logger.warning("Clip speech scan failed: %s", type(exc).__name__)
            yield '{"error":"scan_failed"}\n'
