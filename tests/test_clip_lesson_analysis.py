"""Offline course-ASR, audio extraction and Qwen citation contracts."""

import json
import shutil
import subprocess
from array import array
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.clip_lesson import ClipLesson, ClipLessonAnalysis
from services.features.clip_lessons import analysis, analysis_media, analysis_providers, storage
from services.features.clip_lessons.catalog import org_lesson_id, shared_video_key
from services.knowledge import audio_transcription
from services.knowledge.audio_transcription import TranscriptionFailed
from services.utils import tencent_cos_client as cos


@pytest.fixture(autouse=True)
def offline_cos(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never fall through to a developer's configured bucket."""
    monkeypatch.setattr(cos, "get_cos_client", Mock(side_effect=AssertionError("Unexpected COS access")))
    monkeypatch.setattr(cos, "COS_KEY_PREFIX", "test")


@pytest.mark.asyncio
async def test_course_asr_milliseconds(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the real request builder and task/result parsing against a fake transport."""
    settings = SimpleNamespace(
        DASHSCOPE_API_KEY="mock",
        QWEN_API_KEY=None,
        DASHSCOPE_WORKSPACE_ID=None,
        DASHSCOPE_API_URL="https://asr.test/",
    )
    monkeypatch.setattr(audio_transcription, "config", settings)
    result_url = "https://result.test/transcript"
    sentences = [
        {"begin_time": 3200, "end_time": 3999, "text": " 第二句 "},
        {"begin_time": 100, "end_time": 1500, "text": "第一句"},
        {"begin_time": 100, "end_time": 1525, "text": "补充"},
        {"begin_time": True, "end_time": 5, "text": "invalid"},
        {"begin_time": 45, "end_time": 4, "text": "invalid"},
        {"text": "没有时间"},
    ]

    def respond(request: httpx2.Request) -> httpx2.Response:
        if request.method == "POST":
            assert request.headers["X-DashScope-Async"] == "enable"
            assert json.loads(request.content) == {
                "model": "qwen-audio-3.1-asr-flash-filetrans",
                "input": {"file_urls": ["https://audio.test"]},
                "parameters": {"channel_id": [0], "language_hints": ["zh", "en"]},
            }
            return httpx2.Response(200, json={"output": {"task_id": "task"}})
        if str(request.url) == result_url:
            assert "Authorization" not in request.headers
            return httpx2.Response(200, json={"transcripts": [{"sentences": sentences}]})
        assert str(request.url) == "https://asr.test/tasks/task"
        output = {"task_status": "SUCCEEDED", "result": {"transcription_url": result_url}}
        return httpx2.Response(200, json={"output": output})

    client = httpx2.Client
    monkeypatch.setattr(httpx2, "Client", lambda **kw: client(transport=httpx2.MockTransport(respond), **kw))
    task_id = analysis_providers.submit_audio("https://audio.test")
    assert await analysis_providers.collect_audio(task_id) == [
        {"start_ms": 100, "end_ms": 1525, "text": "第一句 补充"},
        {"start_ms": 3200, "end_ms": 3999, "text": "第二句"},
    ]
    with pytest.raises(TranscriptionFailed):
        analysis_providers.timed_cues([{"text": "untimed"}])


@pytest.mark.asyncio
async def test_activity_citations(monkeypatch: pytest.MonkeyPatch) -> None:
    """A model cannot insert source times or cite a cue absent from the bounded prompt."""
    cues: analysis_providers.Items = [
        {"start_ms": i * 3000 + 250, "end_ms": i * 3000 + 500, "text": "课" * 250} for i in range(1000)
    ]
    first = {"cue": 0, "title": "导入", "summary": "提问"}
    last = {"cue": 999, "title": "回顾", "summary": "总结"}
    chat = AsyncMock(return_value=json.dumps({"activities": [first, last]}))
    monkeypatch.setattr(analysis_providers.llm_service, "chat", chat)
    activities = await analysis_providers.teaching_activities(cues, 1, 2)
    assert [item["start_ms"] for item in activities] == [250, 2997250]
    assert chat.await_args and len(chat.await_args.kwargs["prompt"]) <= 48000
    for invalid in ([first, first], [first, {**last, "cue": 1}], [{**first, "start_ms": 5}], []):
        chat.return_value = json.dumps({"activities": invalid})
        with pytest.raises(ValueError):
            await analysis_providers.teaching_activities(cues, 1, 2)


@pytest.mark.asyncio
async def test_shared_recording_and_vod_staging(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the MP3 through a failed ASR request, then issue a fresh URL without re-rendering."""
    key = shared_video_key(str(uuid4()))
    sign = Mock(return_value="https://cos.test/video.mp4")
    extract = AsyncMock()
    upload = Mock(return_value=True)
    exists = Mock(return_value=False)
    sign_audio = Mock(side_effect=["https://cos.test/audio", "https://cos.test/retry", "https://cos.test/vod"])
    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: True)
    monkeypatch.setattr(storage, "generate_presigned_get_url", sign)
    monkeypatch.setattr(analysis_media, "_extract", extract)
    monkeypatch.setattr(cos, "object_exists", exists)
    monkeypatch.setattr(cos, "upload_file", upload)
    monkeypatch.setattr(cos, "generate_presigned_get_url", sign_audio)
    ranges = ((300, 500), (0, None))
    prefix = "clip-teaching/outputs/2/lesson/analysis/digest"
    with pytest.raises(TimeoutError):
        async with analysis_media.staged_audio(key, None, prefix, ranges) as audio:
            assert audio == "https://cos.test/audio"
            raise TimeoutError()
    assert sign.call_args.args[0] == f"shared/clip-teaching/{key}"
    assert extract.await_args and extract.await_args.args[0] == "https://cos.test/video.mp4"
    assert extract.await_args.args[2] == ranges
    audio_key = f"test/{prefix}/audio.mp3"
    upload.assert_called_once_with(extract.await_args.args[1], audio_key, content_type="audio/mpeg", acl="private")
    exists.return_value = True
    async with analysis_media.staged_audio(key, None, prefix, ranges) as audio:
        assert audio == "https://cos.test/retry"
    assert sign_audio.call_args_list == [call(audio_key, expired=3600)] * 2
    extract.assert_awaited_once()
    upload.assert_called_once()
    sign.assert_called_once()
    exists.return_value = False
    monkeypatch.setattr(analysis_media, "require_vod_credentials", Mock())
    info = {"BasicInfo": {"Status": "Normal", "MediaUrl": "https://vod.test/video.mp4"}, "FileId": "verified"}
    describe = AsyncMock(return_value={"MediaInfoSet": [info]})
    monkeypatch.setattr(analysis_media, "describe_media_infos", describe)
    async with analysis_media.staged_audio(None, "verified", "job2", ranges):
        assert extract.await_args.args[0] == "https://vod.test/video.mp4"
        assert extract.await_args.args[2] == ranges
    with pytest.raises(ValueError, match="VOD"):
        async with analysis_media.staged_audio(None, "different", "job3", ranges):
            pytest.fail("unrelated VOD file")
    assert upload.call_count == 2


@pytest.mark.asyncio
async def test_analysis_output_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail each upload in turn. Keep paid checkpoints private and reuse them on the next claim."""
    catalog_id = str(uuid4())
    user = User(id=4, organization_id=10)
    lesson = ClipLesson(
        id=org_lesson_id(10, catalog_id),
        organization_id=10,
        local_video_key=shared_video_key(catalog_id),
        source_version=1,
        revision=3,
    )
    db = Mock(spec=AsyncSession)
    db.get.return_value = None
    monkeypatch.setattr(analysis, "get_visible_lesson", AsyncMock(return_value=lesson))
    monkeypatch.setattr(analysis, "load_slices", AsyncMock(return_value=[SimpleNamespace(start_ms=5, end_ms=2500)]))
    monkeypatch.setattr(analysis, "scoped_rls_context", lambda *_args: nullcontext(db))

    async def checkpoint(job: analysis.AnalysisJob, **changes: object) -> None:
        row: ClipLessonAnalysis = db.get.return_value
        assert row.job_id == job.job_id and row.status == "processing"
        for name, value in changes.items():
            setattr(row, name, value)

    monkeypatch.setattr(analysis, "_checkpoint", checkpoint)
    monkeypatch.setattr(analysis, "settle_media_usage", AsyncMock())
    monkeypatch.setattr(analysis, "assert_user_media_budget", AsyncMock())
    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: True)
    monkeypatch.setattr(storage, "generate_presigned_get_url", Mock(return_value="https://cos.test/video"))
    monkeypatch.setattr(analysis_media, "_extract", AsyncMock())
    monkeypatch.setattr(cos, "object_exists", Mock(return_value=False))
    monkeypatch.setattr(cos, "generate_presigned_get_url", Mock(return_value="https://cos.test/audio"))
    upload = Mock(side_effect=[False, True])
    put = Mock(side_effect=[False, True, False, True, True])
    monkeypatch.setattr(cos, "upload_file", upload)
    monkeypatch.setattr(cos, "put_json", put)
    submit = Mock(return_value="provider-task")
    cues = [{"start_ms": 2, "end_ms": 800, "text": "上课"}]
    activities = [{"start_ms": 2, "title": "导入", "summary": "上课"}]
    collect = AsyncMock(return_value=cues)
    generate = AsyncMock(return_value=activities)
    monkeypatch.setattr(analysis_providers, "submit_audio", submit)
    monkeypatch.setattr(analysis_providers, "collect_audio", collect)
    monkeypatch.setattr(analysis_providers, "teaching_activities", generate)

    for attempt in range(4):
        _, job = await analysis.start_analysis(db, user, lesson.id, 1, 3)
        assert job is not None
        db.get.return_value = db.add.call_args.args[0]
        await analysis.run_analysis(job)
        result = await analysis.read_analysis(db, user, lesson.id)
        assert result["status"] == ("ready" if attempt == 3 else "failed")
        assert result["cues"] == (cues if attempt else [])
        assert result["activities"] == (activities if attempt == 3 else [])
        assert submit.call_count == collect.await_count == int(attempt >= 1)
        assert generate.await_count == int(attempt >= 2)

    submit.assert_called_once_with("https://cos.test/audio")
    collect.assert_awaited_once_with("provider-task")
    generate.assert_awaited_once_with(cues, 4, 10)
    digest = db.get.call_args.args[1].split(":")[-1]
    prefix = f"test/clip-teaching/outputs/10/{lesson.id}/analysis/{digest}"
    assert [item.args[1] for item in upload.call_args_list] == [f"{prefix}/audio.mp3"] * 2
    captions = call(f"{prefix}/captions.json", {"timebase": "sequence", "cues": cues}, acl="private")
    outline = call(f"{prefix}/activities.json", {"timebase": "sequence", "activities": activities}, acl="private")
    assert put.call_args_list == [captions, captions, outline, captions, outline]

    # A second school gets the same validated data but no path, credentials or claim details.
    lesson.id, lesson.organization_id = org_lesson_id(20, catalog_id), 20
    cached, duplicate = await analysis.start_analysis(db, User(id=7, organization_id=20), lesson.id, 1, 3)
    assert duplicate is None and db.get.call_args.args[1] == f"sequence:{digest}"
    assert cached == {
        "source_version": 1,
        "revision": 3,
        "editing_finished": True,
        "timebase": "sequence",
        "status": "ready",
        "cues": cues,
        "activities": activities,
    }


@pytest.mark.asyncio
async def test_local_recording_extracts_audio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Use a real, synthetic MP4 soundtrack when ffmpeg is available. Hosting remains mocked."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("Requires ffmpeg")
    key = storage.lesson_video_key(str(uuid4()), ".mp4")
    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: False)
    monkeypatch.setattr(storage, "_ROOT", tmp_path / "clip-lessons")
    path = storage.local_video_file(key)
    path.parent.mkdir(parents=True)
    subprocess.run(
        [ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "aac", str(path)],
        check=True,
        timeout=15,
    )
    publish = Mock(return_value=("token", "https://host.test/audio"))
    revoke = Mock()
    monkeypatch.setattr(analysis_media, "publish_audio", publish)
    monkeypatch.setattr(analysis_media, "revoke_audio", revoke)
    async with analysis_media.staged_audio(key, None, "job", ((0, None),)) as url:
        extracted = Path(publish.call_args.args[0])
        assert url == "https://host.test/audio"
        assert extracted.suffix == ".mp3" and extracted.stat().st_size > 1000
    revoke.assert_called_once_with("token")
    assert not extracted.exists() and path.is_file()


@pytest.mark.asyncio
async def test_rendered_sequence_audio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Decode the hosted MP3: play the last tone, the first twice, never the removed middle tone."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not shutil.which("ffprobe"):
        pytest.skip("Requires ffmpeg and ffprobe")
    key = storage.lesson_video_key(str(uuid4()), ".mov")
    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: False)
    monkeypatch.setattr(storage, "_ROOT", tmp_path / "clip-lessons")
    path = storage.local_video_file(key)
    path.parent.mkdir(parents=True)
    command = [ffmpeg, "-nostdin", "-v", "error"]
    tones = []
    for hz in (400, 800, 1200):
        tones.extend(["-f", "lavfi", "-i", f"sine=frequency={hz}:sample_rate=16000:duration=1"])
    video = ["-f", "lavfi", "-i", "color=d=3.2:s=16x16:r=25"]
    streams = ["-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1[out]", "-map", "3:v", "-map", "[out]"]
    subprocess.run(
        [*command, *tones, *video, *streams, "-c:v", "mpeg4", "-c:a", "pcm_s16le", str(path)],
        check=True,
        timeout=15,
    )
    publish = Mock(return_value=("token", "https://host.test/audio"))
    monkeypatch.setattr(analysis_media, "publish_audio", publish)
    monkeypatch.setattr(analysis_media, "revoke_audio", Mock())
    ranges = ((2500, None), (100, 600), (100, 600))
    async with analysis_media.staged_audio(key, None, "job", ranges):
        decoded = subprocess.run(
            [*command, "-i", publish.call_args.args[0], "-f", "s16le", "-"],
            check=True,
            capture_output=True,
            timeout=15,
        )
        samples = array("h", decoded.stdout)
        # The video's final 200 ms are silent, but count toward the offset of both replays.
        assert len(samples) == 27200 and max(map(abs, samples[8800:10400])) < 10
        for offset, hz in ((0, 1200), (11200, 400), (19200, 400)):
            window = samples[offset + 800 : offset + 7200]
            crossings = sum(a < 0 <= b for a, b in zip(window, window[1:], strict=False))
            assert abs(crossings - hz * 0.4) <= 1
    with pytest.raises(ValueError, match="Empty sequence"):
        async with analysis_media.staged_audio(key, None, "empty", ()):
            pytest.fail("Empty sequence must never be published")
    publish.assert_called_once()
