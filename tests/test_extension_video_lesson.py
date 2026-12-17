"""A captured video soundtrack becomes a teaching-design document."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from config.database import get_async_db
from routers.api.extension_video_lesson import router
from services.knowledge.extension_video_audio import (
    VideoLessonError,
    audio_payload_code,
    audio_suffix,
    ffmpeg_extract_args,
    lesson_audio_path,
    media_kind,
)
from services.knowledge.extension_video_lesson import (
    VIDEO_LESSON_ASR_MODEL,
    VIDEO_LESSON_LLM_MODEL,
    limit_lesson_stages,
    read_video_lesson_status,
    run_video_lesson_job,
    video_mindmap_binding,
    video_transcript_markdown,
)
from services.mindmate.teaching_design_models import (
    ActivityStage,
    TeachingDesignSpec,
    ThinkingPointRow,
)
from utils.auth import get_current_user

app = FastAPI()
app.include_router(router, prefix="/api")

_M4A = b"\x00\x00\x00\x1cftypM4A " + b"\x00" * 8
_DASH = b"\x00\x00\x00\x18ftypdash" + b"\x00" * 8


def _user() -> SimpleNamespace:
    """Signed-in teacher. Students are gated before a job is stored."""
    user = SimpleNamespace()
    user.id = 42
    user.role = "teacher"
    user.organization_id = 7
    user.name = "林老师"
    return user


@pytest.fixture(name="client")
def fixture_client() -> TestClient:
    """Route client with the video lesson router mounted."""
    return TestClient(app)


@pytest.fixture(autouse=True)
def clear_dependency_overrides() -> Generator[None, None, None]:
    """Reset FastAPI dependency overrides around each test."""
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def _override_user_and_db() -> None:
    """Skip auth and the database for the route tests."""
    app.dependency_overrides[get_current_user] = _user

    async def _db_override():
        yield None

    app.dependency_overrides[get_async_db] = _db_override


def test_transcript_markdown_is_the_document_stored_for_a_video() -> None:
    """The soundtrack becomes one markdown document, and a second wrap does not add another heading."""
    document = video_transcript_markdown("睡眠课", "老师讲了睡眠。")
    assert document == "# 睡眠课\n\n老师讲了睡眠。"
    assert video_transcript_markdown("其他", document) == document
    assert video_transcript_markdown("", "只有正文") == "# 视频转写\n\n只有正文"
    content, prompt_kind, persist_kind = video_mindmap_binding("video", "睡眠课", "老师讲了睡眠。")
    assert content == document
    assert prompt_kind == "document"
    assert persist_kind == "video"
    again, prompt_again, persist_again = video_mindmap_binding("video", "其他", document)
    assert again == document
    assert prompt_again == "document"
    assert persist_again == "video"
    plain, web_prompt, web_persist = video_mindmap_binding("web", "页面", "  正文  ")
    assert plain == "正文"
    assert web_prompt == "web"
    assert web_persist == "web"


def test_video_lesson_uses_the_current_dashscope_models() -> None:
    """Transcription is the long-file speech model. The lesson plan is Qwen 3.8 Flash."""
    assert VIDEO_LESSON_ASR_MODEL == "qwen-audio-3.1-asr-flash-filetrans"
    assert VIDEO_LESSON_LLM_MODEL == "qwen3.8-flash"


def test_media_kind_keeps_audio_and_sends_containers_to_ffmpeg() -> None:
    """Bilibili DASH is a container. An m4a, mp3, or wav file can be transcribed as-is."""
    assert media_kind(b"ID3" + b"x" * 8) == "audio"
    assert media_kind(b"RIFF" + b"\x00" * 4 + b"WAVE") == "audio"
    assert media_kind(_M4A) == "audio"
    assert media_kind(_DASH) == "container"
    assert media_kind(b"\x1a\x45\xdf\xa3" + b"\x00" * 8) == "container"
    assert media_kind(b"\xff\xd8\xff") == "unknown"
    assert audio_suffix(b"ID3") == ".mp3"
    assert audio_suffix(_M4A) == ".m4a"
    assert audio_payload_code(0) == "empty_audio"
    assert audio_payload_code(128 * 1024 * 1024 + 1) == "audio_too_large"
    assert audio_payload_code(32) == ""


def test_ffmpeg_args_keep_speech_and_drop_the_picture() -> None:
    """One mono 16 kHz AAC track is enough for the transcription model."""
    assert ffmpeg_extract_args("ffmpeg", "in.m4s", "out.m4a") == [
        "ffmpeg",
        "-y",
        "-i",
        "in.m4s",
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        "64k",
        "-c:a",
        "aac",
        "out.m4a",
    ]


def test_audio_file_is_renamed_without_ffmpeg(tmp_path: Path) -> None:
    """A real audio upload does not need ffmpeg."""
    source = tmp_path / "source.bin"
    source.write_bytes(b"ID3" + b"x" * 32)
    dest = lesson_audio_path(source)
    assert dest.name == "lesson.mp3"
    assert dest.read_bytes().startswith(b"ID3")
    assert not source.exists()


def test_picture_upload_is_refused(tmp_path: Path) -> None:
    """ASR receives the soundtrack. A film is not converted on the server."""
    source = tmp_path / "source.bin"
    film = Path("chrome-extension/test/fixtures/tiny-video.mp4").read_bytes()
    source.write_bytes(film)
    with pytest.raises(VideoLessonError) as caught:
        lesson_audio_path(source)
    assert caught.value.code == "not_audio"
    assert source.is_file()


def test_container_without_ffmpeg_names_the_missing_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A DASH soundtrack says ffmpeg is required instead of calling LibreOffice."""
    monkeypatch.setattr("services.knowledge.extension_video_audio.shutil.which", lambda _name: None)
    source = tmp_path / "source.bin"
    source.write_bytes(_DASH)
    with pytest.raises(VideoLessonError) as caught:
        lesson_audio_path(source)
    assert caught.value.code == "ffmpeg_required"


def test_limit_lesson_stages_keeps_four_and_fills_a_blank_plan() -> None:
    """The template prints 环节1–3 in the table and 环节4 in the overflow section."""
    stages = [ActivityStage(title=f"环节{index}", teacher_actions=["讲"]) for index in range(1, 6)]
    capped = limit_lesson_stages(
        TeachingDesignSpec(title="睡眠", activities=stages),
        title="页面标题",
        teacher_name="林老师",
        language="zh",
    )
    assert [item.title for item in capped.activities] == ["环节1", "环节2", "环节3", "环节4"]
    assert capped.teacher == "林老师"

    blank = limit_lesson_stages(
        TeachingDesignSpec(),
        title="睡眠课",
        teacher_name="",
        language="zh",
    )
    assert blank.title == "睡眠课"
    assert len(blank.activities) == 1
    assert blank.activities[0].title == "课堂讲解"

    english = limit_lesson_stages(TeachingDesignSpec(), title="Sleep", teacher_name="", language="en")
    assert english.activities[0].title == "Lesson"


def test_limit_lesson_stages_keeps_thinking_rows_inside_the_table() -> None:
    """Unknown categories and extra rows never spill into another 思维训练点 slot."""
    points = [ThinkingPointRow("问题情境", f"问题{index}", "短") for index in range(1, 5)]
    points.append(ThinkingPointRow("其他", "不算", "短"))
    points.append(ThinkingPointRow("认知冲突", "", "没有训练点"))
    points.append(ThinkingPointRow("变式运用", "讲故事", "意" * 120))
    limited = limit_lesson_stages(
        TeachingDesignSpec(
            title="书戴嵩画牛",
            activities=[ActivityStage(title="导入", teacher_actions=["写课题"])],
            thinking_points=points,
        ),
        title="书戴嵩画牛",
        teacher_name="",
        language="zh",
    )
    by_category: dict[str, list[ThinkingPointRow]] = {}
    for row in limited.thinking_points:
        by_category.setdefault(row.category, []).append(row)
    assert [row.point for row in by_category["问题情境"]] == ["问题1", "问题2", "问题3"]
    assert "认知冲突" not in by_category
    assert "其他" not in by_category
    assert len(by_category["变式运用"][0].intent) == 100


def test_route_rejects_an_empty_upload(client: TestClient) -> None:
    """An empty file never starts a transcription job."""
    _override_user_and_db()
    with patch(
        "routers.api.extension_video_lesson.check_endpoint_rate_limit",
        new_callable=AsyncMock,
    ):
        response = client.post(
            "/api/extension/video_teaching_design",
            files={"file": ("lesson.bin", b"", "application/octet-stream")},
            data={"language": "zh", "page_title": "睡眠"},
        )
    assert response.status_code == 400
    assert response.json()["detail"] == "empty_audio"


def test_route_rejects_audio_over_the_limit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """The body limit is enforced before a job is stored."""
    _override_user_and_db()
    monkeypatch.setattr("routers.api.extension_video_lesson.MAX_VIDEO_AUDIO_BYTES", 8)
    with patch(
        "routers.api.extension_video_lesson.check_endpoint_rate_limit",
        new_callable=AsyncMock,
    ):
        response = client.post(
            "/api/extension/video_teaching_design",
            files={"file": ("lesson.bin", b"0123456789", "application/octet-stream")},
            data={"language": "zh"},
        )
    assert response.status_code == 413
    assert response.json()["detail"] == "audio_too_large"


def test_route_accepts_audio_and_returns_a_job(client: TestClient) -> None:
    """The upload returns as soon as the bytes are stored. Transcription continues after."""
    _override_user_and_db()
    with (
        patch(
            "routers.api.extension_video_lesson.check_endpoint_rate_limit",
            new_callable=AsyncMock,
        ),
        patch(
            "routers.api.extension_video_lesson.create_video_lesson_job",
            new_callable=AsyncMock,
            return_value="job-12345678",
        ),
        patch(
            "routers.api.extension_video_lesson.run_video_lesson_job",
            new_callable=AsyncMock,
        ) as run_job,
    ):
        response = client.post(
            "/api/extension/video_teaching_design",
            files={"file": ("lesson.m4a", _M4A, "audio/mp4")},
            data={"language": "zh", "page_title": "睡眠课"},
        )
    assert response.status_code == 202
    assert response.json()["job_id"] == "job-12345678"
    run_job.assert_awaited_once_with("job-12345678")


def test_route_starts_a_transcript_job(client: TestClient) -> None:
    """A mind map asks for speech only. The lesson-plan writer is not started from this flag."""
    _override_user_and_db()
    with (
        patch(
            "routers.api.extension_video_lesson.check_endpoint_rate_limit",
            new_callable=AsyncMock,
        ),
        patch(
            "routers.api.extension_video_lesson.create_video_lesson_job",
            new_callable=AsyncMock,
            return_value="job-12345678",
        ) as create_job,
        patch(
            "routers.api.extension_video_lesson.run_video_lesson_job",
            new_callable=AsyncMock,
        ),
    ):
        response = client.post(
            "/api/extension/video_teaching_design",
            files={"file": ("lesson.m4a", _M4A, "audio/mp4")},
            data={"language": "zh", "page_title": "睡眠课", "purpose": "transcript"},
        )
    assert response.status_code == 202
    assert create_job.await_args is not None
    assert create_job.await_args.kwargs["purpose"] == "transcript"


def test_route_rejects_an_unknown_purpose(client: TestClient) -> None:
    """Only a lesson plan or a transcript may be requested."""
    _override_user_and_db()
    with patch(
        "routers.api.extension_video_lesson.check_endpoint_rate_limit",
        new_callable=AsyncMock,
    ):
        response = client.post(
            "/api/extension/video_teaching_design",
            files={"file": ("lesson.m4a", _M4A, "audio/mp4")},
            data={"language": "zh", "purpose": "mindmap"},
        )
    assert response.status_code == 400
    assert response.json()["detail"] == "invalid_purpose"


def test_status_includes_the_transcript_for_a_finished_mindmap_job() -> None:
    """The mind map tab polls until the spoken text is ready."""
    record = {
        "purpose": "transcript",
        "stage": "done",
        "error": "",
        "title": "睡眠",
        "transcript": "老师讲了睡眠。",
    }
    with patch(
        "services.knowledge.extension_video_lesson._job_for_user",
        new_callable=AsyncMock,
        return_value=record,
    ):
        body = asyncio.run(read_video_lesson_status("job-12345678", 42))
    assert body["transcript"] == "老师讲了睡眠。"
    assert body["stage"] == "done"


def test_status_omits_the_transcript_until_speech_is_ready() -> None:
    """A running job and a lesson plan never return the spoken text."""
    running = {
        "purpose": "transcript",
        "stage": "transcribing",
        "error": "",
        "title": "睡眠",
        "transcript": "",
    }
    lesson = {
        "purpose": "lesson",
        "stage": "done",
        "error": "",
        "title": "睡眠",
        "transcript": "secret",
    }
    with patch(
        "services.knowledge.extension_video_lesson._job_for_user",
        new_callable=AsyncMock,
        side_effect=[running, lesson],
    ):
        pending = asyncio.run(read_video_lesson_status("job-12345678", 42))
        finished = asyncio.run(read_video_lesson_status("job-12345678", 42))
    assert "transcript" not in pending
    assert "transcript" not in finished


def test_transcript_job_stores_speech_and_skips_the_lesson_plan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ticking the video box transcribes. It does not write the teaching-design document."""
    work = tmp_path / "job"
    work.mkdir()
    audio = work / "lesson.m4a"
    audio.write_bytes(b"ID3" + b"x" * 16)
    record = {
        "purpose": "transcript",
        "language": "zh",
        "title": "睡眠",
        "user_id": 42,
        "work_dir": str(work),
    }
    monkeypatch.setattr("services.knowledge.extension_video_lesson.video_lesson_root", lambda: tmp_path)
    merge = AsyncMock(return_value=True)
    with (
        patch("services.knowledge.extension_video_lesson._read_job", new_callable=AsyncMock, return_value=record),
        patch("services.knowledge.extension_video_lesson.lesson_audio_path", return_value=audio),
        patch("services.knowledge.extension_video_lesson.transcribe_audio_file", return_value="老师讲了睡眠。"),
        patch("services.knowledge.extension_video_lesson._merge", merge),
        patch("services.knowledge.extension_video_lesson._write_docx", new_callable=AsyncMock) as write_docx,
    ):
        asyncio.run(run_video_lesson_job("job-12345678"))
    write_docx.assert_not_called()
    assert merge.await_args is not None
    assert merge.await_args.kwargs["stage"] == "done"
    assert merge.await_args.kwargs["transcript"] == "# 睡眠\n\n老师讲了睡眠。"


def test_lesson_job_still_writes_the_plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Export lesson plan still fills the teaching-design document after speech."""
    work = tmp_path / "job"
    work.mkdir()
    audio = work / "lesson.m4a"
    audio.write_bytes(b"ID3" + b"x" * 16)
    record = {
        "purpose": "lesson",
        "language": "zh",
        "title": "睡眠",
        "user_id": 42,
        "work_dir": str(work),
    }
    monkeypatch.setattr("services.knowledge.extension_video_lesson.video_lesson_root", lambda: tmp_path)
    with (
        patch("services.knowledge.extension_video_lesson._read_job", new_callable=AsyncMock, return_value=record),
        patch("services.knowledge.extension_video_lesson.lesson_audio_path", return_value=audio),
        patch("services.knowledge.extension_video_lesson.transcribe_audio_file", return_value="老师讲了睡眠。"),
        patch("services.knowledge.extension_video_lesson._merge", new_callable=AsyncMock, return_value=True),
        patch("services.knowledge.extension_video_lesson._write_docx", new_callable=AsyncMock) as write_docx,
    ):
        asyncio.run(run_video_lesson_job("job-12345678"))
    write_docx.assert_awaited()


def test_status_rejects_a_short_job_id(client: TestClient) -> None:
    """Ids we did not issue never reach Redis."""
    _override_user_and_db()
    response = client.get("/api/extension/video_teaching_design/short")
    assert response.status_code == 404
    assert response.json()["detail"] == "job_not_found"
