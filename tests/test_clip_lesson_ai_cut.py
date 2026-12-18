"""Offline voice-activity tests. No ASR, lesson recordings or cloud credentials."""

import asyncio
import base64
import json
import shutil
import struct
import subprocess
from collections import OrderedDict
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from services.features.clip_lessons import ai_cut, storage
from services.features.clip_lessons.classroom_audio import ClassroomAudio
from services.utils import tencent_cos_client as cos


def test_classroom_speech_and_uncertain_noise() -> None:
    """Protect busy rooms and faint responses, while selecting a long quiet exercise."""
    gaps = ai_cut.SpeechGaps()
    for amplitude, score, count in [
        (0.15, 0.9, 160),
        (0.001, 0.0, 512),
        (0.15, 0.9, 160),
        (0.1, 0.0, 512),
        (0.15, 0.9, 160),
        (0.001, 0.21, 512),
        (0.15, 0.9, 160),
    ]:
        gaps.consume(Mock(return_value=score), struct.pack("<f", amplitude) * 512 * count)
    result = gaps.finish(1)
    assert result["gaps"] == [
        {"start_ms": 5120, "end_ms": 21504, "review": False},
        {"start_ms": 26624, "end_ms": 43008, "review": True},
        {"start_ms": 48128, "end_ms": 64512, "review": True},
    ]
    assert result["activity"]


def test_mixed_activity_is_a_relative_estimate() -> None:
    """A steady loud voiced section contrasts with variable single-voice speech."""
    levels = ([-45.0] * 16 + [-22.0] * 16) * 50 + [-18.0] * 1024
    features = ClassroomAudio(levels, [0.95] * len(levels))
    activity = features.classify([])["activity"]
    assert isinstance(activity, list)
    assert activity[0]["kind"] == "voice" and activity[-1]["kind"] == "mixed"
    assert activity[-1]["end_ms"] == len(levels) * 32


@pytest.mark.asyncio
async def test_cos_audio_outputs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cache hits work across processes, but never cross recording or organization boundaries."""
    objects: dict[str, bytes] = {}

    def upload(data: bytes, key: str, **_kwargs) -> bool:
        objects[key] = data
        return True

    async def decode(_source: str) -> Mock:
        stream = asyncio.StreamReader()
        stream.feed_data(struct.pack("<f", 0.12) * 512 * 16 + bytes(512 * 4 * 200))
        stream.feed_eof()
        return Mock(stdout=stream, returncode=0, wait=AsyncMock(return_value=0))

    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: True)
    monkeypatch.setattr(cos, "get_object_bytes", lambda key, **_kw: objects.get(key))
    monkeypatch.setattr(cos, "upload_bytes", upload)
    monkeypatch.setattr(ai_cut, "video_source", AsyncMock(return_value="media"))
    monkeypatch.setattr(ai_cut, "_decode", decode)
    monkeypatch.setattr(ai_cut, "_PEAK_CACHE", OrderedDict())
    detector = Mock()
    detector.process.side_effect = lambda frame: 0.95 if any(frame) else 0.01
    monkeypatch.setattr(ai_cut, "SileroVAD", Mock(return_value=detector))
    recording = ai_cut.Recording(1, "video", None, 7, "lesson")
    wave = [json.loads(event) async for event in ai_cut.waveform_events(recording)]
    scan = [json.loads(event) async for event in ai_cut.scan_events(recording)]
    assert wave[-1]["complete"] and scan[-1]["gaps"][0]["review"] is False
    assert len(objects) == 2 and all("clip-teaching/outputs/7/lesson/recording/" in key for key in objects)
    monkeypatch.setattr(ai_cut, "_PEAK_CACHE", OrderedDict())
    monkeypatch.setattr(ai_cut, "video_source", AsyncMock(side_effect=ValueError()))
    monkeypatch.setattr(ai_cut, "SileroVAD", None)
    reopened = [json.loads(event) async for event in ai_cut.waveform_events(recording)]
    assert reopened[0]["peaks"] == wave[0]["peaks"] and reopened[0]["complete"]
    assert [json.loads(event) async for event in ai_cut.scan_events(recording)] == [scan[-1]]
    for other in [ai_cut.Recording(2, "video", None, 7, "lesson"), ai_cut.Recording(1, "video", None, 8, "lesson")]:
        assert [json.loads(event) async for event in ai_cut.scan_events(other)] == [{"error": "unavailable"}]
        assert [json.loads(event) async for event in ai_cut.waveform_events(other)] == [{"error": "waveform_failed"}]


@pytest.mark.asyncio
async def test_failed_upload_never_completes_or_populates_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed COS write must be retried on reopen, not hidden by a worker-local hit."""
    recording = ai_cut.Recording(1, "video", None, 7, "retry")

    async def decode(_source: str) -> Mock:
        stream = asyncio.StreamReader()
        stream.feed_data(bytes(512 * 4))
        stream.feed_eof()
        return Mock(stdout=stream, returncode=0, wait=AsyncMock(return_value=0))

    upload = Mock(side_effect=[False, False, True])
    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: True)
    monkeypatch.setattr(cos, "get_object_bytes", Mock(return_value=None))
    monkeypatch.setattr(cos, "upload_bytes", upload)
    monkeypatch.setattr(ai_cut, "video_source", AsyncMock(return_value="video"))
    monkeypatch.setattr(ai_cut, "_decode", decode)
    monkeypatch.setattr(ai_cut, "_PEAK_CACHE", OrderedDict())
    monkeypatch.setattr(ai_cut, "SileroVAD", Mock(return_value=Mock(process=Mock(return_value=0.0))))
    failed = [json.loads(event) async for event in ai_cut.waveform_events(recording)]
    assert failed[-1] == {"error": "waveform_failed"} and not any(event.get("complete") for event in failed)
    scan = [json.loads(event) async for event in ai_cut.scan_events(recording)]
    assert scan[-1] == {"error": "storage_failed"}
    retried = [json.loads(event) async for event in ai_cut.waveform_events(recording)]
    assert retried[-1]["complete"] and upload.call_count == 3
    assert all(item.kwargs["acl"] == "private" for item in upload.call_args_list)


def test_waveform_transients() -> None:
    """Preserve a single negative transient, hard clipping and the last partial window."""
    samples = [0.0] * 256 + [-0.25] + [0.0] * 255 + [1.5]
    assert ai_cut.waveform_peaks(struct.pack("<513f", *samples)) == bytes([0, 128, 255])


@pytest.mark.asyncio
async def test_waveform_stream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Real audio crosses a batch boundary, then reopens from a version-specific cache."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("Requires FFmpeg")
    path = tmp_path / "tone.mov"
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=16000:duration=1,adelay=16384:all=1",
            "-c:a",
            "pcm_s16le",
            str(path),
        ],
        check=True,
        timeout=15,
    )
    source = AsyncMock(return_value=str(path))
    monkeypatch.setattr(ai_cut, "video_source", source)
    monkeypatch.setattr(ai_cut, "SileroVAD", None)
    recording = ai_cut.Recording(1, str(path), None)
    events = [json.loads(item) async for item in ai_cut.waveform_events(recording)]
    assert [item["complete"] for item in events] == [False, False, True]
    assert all(item["step_ms"] == 16 for item in events)
    assert base64.b64decode(events[0]["peaks"]) == bytes(1024)
    tone = base64.b64decode(events[1]["peaks"])
    assert len(tone) == 63 and min(tone) > 0
    path.unlink()
    cached = [json.loads(item) async for item in ai_cut.waveform_events(recording)]
    assert len(cached) == 1 and cached[0]["complete"]
    assert base64.b64decode(cached[0]["peaks"]) == bytes(1024) + tone
    source.assert_awaited_once()
    updated = ai_cut.Recording(2, str(path), None)
    assert [json.loads(item) async for item in ai_cut.waveform_events(updated)] == [{"error": "waveform_failed"}]


def test_speech_gaps() -> None:
    """A brief reply separates two long gaps; a weak isolated frame need not interrupt one."""
    gaps = ai_cut.SpeechGaps()
    for score in [0.8] + [0.01] * 200 + [0.38, 0.4] + [0.02] * 100 + [0.36] + [0.1] * 100:
        gaps.observe(score)
    assert gaps.finish(7) == {
        "source_version": 7,
        "has_speech": True,
        "gaps": [{"start_ms": 32, "end_ms": 6432}, {"start_ms": 6496, "end_ms": 12928}],
    }


def test_short_waits_and_missing_voice() -> None:
    """Short thinking pauses and unsupported speech must not trigger a blanket cut."""
    gaps = ai_cut.SpeechGaps()
    for score in [0.0] * 120 + [0.9] + [0.0] * 150:
        gaps.observe(score)
    assert not gaps.finish(1)["gaps"]
    silent = ai_cut.SpeechGaps()
    for _ in range(1000):
        silent.observe(0.0)
    assert silent.finish(1) == {"source_version": 1, "has_speech": False, "gaps": []}


@pytest.mark.asyncio
async def test_silent_media_stream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the actual FFmpeg pipe, local model and progress events on silent audio."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("Requires FFmpeg")
    path = tmp_path / "quiet.mov"
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo:d=12.05",
            "-c:a",
            "pcm_s16le",
            str(path),
        ],
        check=True,
        timeout=15,
    )
    monkeypatch.setattr(ai_cut, "video_source", AsyncMock(return_value=str(path)))
    recording = ai_cut.Recording(6, "private", None)
    events = [json.loads(item) async for item in ai_cut.scan_events(recording)]
    assert events[0] == {"scanned_ms": 0}
    assert events[1] == {"scanned_ms": 10240}
    assert events[-1] == {"source_version": 6, "has_speech": False, "gaps": []}
    path.unlink()
    failed = [json.loads(item) async for item in ai_cut.scan_events(recording)]
    assert failed[-1] == {"error": "scan_failed"}
