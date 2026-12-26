"""Offline course studio generation, including the real reader and provider wire formats."""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import httpx2
import pytest

from services.features.training_center import studio_content as studio
from services.features.training_center.course_storage import course_prefix, lesson_key
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.quiz_bank import QuizBank
from services.features.training_center.transcript import Transcript, parse_transcript
from services.knowledge import audio_transcription

_COURSE = "cb089da9-018d-449f-9966-0fc5668c8ff0"
_LESSON = "34218a95-41ec-4c91-8c35-02102dc166b4"
_KEY = lesson_key(_COURSE, "intro.mp4")
_AUDIO_URL = "https://private.example/audio?signature=fake"
_RESULT_URL = "https://results.example/transcript"


@pytest.fixture(autouse=True, name="storage")
def _storage(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Replace the entire COS client, including upload, signing and cleanup."""
    storage = Mock()
    storage.generate_presigned_get_url.return_value = _AUDIO_URL
    monkeypatch.setattr(studio, "cos", storage)
    return storage


@pytest.fixture(autouse=True, name="offline")
def _offline(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """No test can use a configured API key or HTTP transport."""
    settings = SimpleNamespace(
        DASHSCOPE_API_URL="https://asr.example/api/v1/",
        DASHSCOPE_API_KEY="asr-test",
        DASHSCOPE_ASR_FILETRANS_MODEL="configured-asr",
        DASHSCOPE_WORKSPACE_ID="workspace-test",
        QWEN_API_KEY="quiz-test",
        QWEN_MODEL_GENERATION="configured-qwen",
        QWEN_API_URL="https://quiz.example/chat/completions",
    )
    monkeypatch.setattr(studio, "config", settings)
    monkeypatch.setattr(audio_transcription, "config", settings)
    send = Mock(side_effect=AssertionError("Unexpected provider call"))
    monkeypatch.setattr(httpx2, "Client", partial(httpx2.Client, transport=httpx2.MockTransport(send)))
    return send


def _transcript(count: int = 22, text: str = "课程要点") -> Transcript:
    rows = [(i * 1000, f"{text}{i}") for i in range(count)]
    raw = studio.render_captions(_KEY, count * 1000, rows)
    transcript = parse_transcript(raw, _KEY, count * 1000)
    assert transcript
    return transcript


def test_author_captions_round_trip() -> None:
    """Metadata is bound to the intended key and the reader sees each edit in order."""
    raw = studio.render_captions(_KEY, 3_604_000, [(0, "你好"), (3_603_000, "World")])
    assert b"[01:00:03] World" in raw
    assert parse_transcript(raw, lesson_key(_COURSE, "another.mp4"), 3_604_000) is None
    transcript = parse_transcript(raw, _KEY, 3_604_000)
    assert transcript
    assert [(cue.start_ms, cue.text) for cue in transcript.cues] == [(0, "你好"), (3_603_000, "World")]
    assert transcript.cues[-1].end_ms == 3_604_000


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [(0, "ok"), (0, "same")],
        [(1, "ok"), (999, "would merge")],
        [(1000, "ok"), (0, "earlier")],
        [(False, "boolean")],
        [(-1, "before")],
        [(1500, "at end")],
        [(0, "")],
        [(0, "a\n[00:00:01] injected")],
        [(0, "blank follows"), (1000, "   ")],
        [(0, "unicode\u2028break")],
        [(0, "\x00")],
        [(0.2, "not int")],
        [(0, None)],
        [(0,)],
        [(0, "\ud800")],
    ],
)
def test_reject_invalid_rows(rows: Any) -> None:
    """Never silently merge, discard or inject author rows."""
    with pytest.raises(TrainingCenterError, match="^bad_captions$"):
        studio.render_captions(_KEY, 1500, rows)


def test_reject_unreadable_captions() -> None:
    """Respect canonical paths, duration, and the reader's byte limit."""
    with pytest.raises(TrainingCenterError, match="bad_video_key"):
        studio.render_captions("shared/training-center/lessons/intro.mp4", 3000, [(0, "你好")])
    with pytest.raises(TrainingCenterError, match="bad_duration"):
        studio.render_captions(_KEY, 0, [(0, "你好")])
    with pytest.raises(TrainingCenterError, match="captions_too_large"):
        studio.render_captions(_KEY, 1000, [(0, "课" * 180_000)])


def _asr_responses(sentences: list[dict[str, Any]]) -> list[httpx2.Response]:
    return [
        httpx2.Response(200, json={"output": {"task_id": "task-1"}}),
        httpx2.Response(
            200, json={"output": {"task_status": "SUCCEEDED", "result": {"transcription_url": _RESULT_URL}}}
        ),
        httpx2.Response(200, json={"transcripts": [{"sentences": sentences}]}),
    ]


def test_generate_captions_with_local_ffmpeg(tmp_path: Path, offline: Mock, storage: Mock) -> None:
    """Exercise real local MP4 audio extraction when FFmpeg or its imageio fallback is present."""
    try:
        encoder = studio.ffmpeg_binary()
    except RuntimeError:
        pytest.skip("FFmpeg not installed")
    source = tmp_path / "lesson.mp4"
    subprocess.run(
        [encoder, "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=2", str(source)],
        check=True,
        timeout=10,
    )
    offline.side_effect = _asr_responses(
        [
            {"begin_time": 123, "text": "第一句。"},
            {"begin_time": 567, "text": "第二句。"},
            {"begin_time": 1400, "text": "第三句。"},
        ]
    )
    raw = studio.generate_captions(source, _KEY, 2000)
    result = parse_transcript(raw, _KEY, 2000)
    assert result
    assert [(cue.start_ms, cue.text) for cue in result.cues] == [(0, "第一句。 第二句。"), (1000, "第三句。")]
    upload = storage.upload_file.call_args
    audio, key = upload.args
    assert key.startswith(course_prefix(_COURSE) + "asr-audio/") and key.endswith(".mp3")
    assert upload.kwargs == {"content_type": "audio/mpeg", "acl": "private"}
    assert not audio.exists() and source.exists()
    storage.delete_object.assert_called_once_with(key)
    submit, poll, download = [call.args[0] for call in offline.call_args_list]
    assert json.loads(submit.content)["model"] == "configured-asr"
    assert json.loads(submit.content)["input"] == {"file_urls": [_AUDIO_URL]}
    assert submit.headers["X-DashScope-Async"] == "enable"
    assert poll.url.path.endswith("/tasks/task-1")
    assert "authorization" not in download.headers


def test_no_staging_on_local_failure(tmp_path: Path, storage: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unusable input or decoder must not trigger remote operations."""
    source = tmp_path / "lesson.mp4"
    with pytest.raises(TrainingCenterError, match="no_video"):
        studio.generate_captions(source, _KEY, 2000)
    source.touch()
    monkeypatch.setattr(studio, "ffmpeg_binary", Mock(side_effect=RuntimeError))
    with pytest.raises(TrainingCenterError, match="ffmpeg_unavailable"):
        studio.generate_captions(source, _KEY, 2000)
    storage.upload_file.assert_not_called()
    storage.delete_object.assert_not_called()


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        ("sign", "audio_staging_failed"),
        ("upload", "audio_staging_failed"),
        ("submit", "asr_failed"),
        ("failed", "asr_failed"),
        ("timeout", "asr_timeout"),
        ("untimed", "asr_invalid_result"),
        ("late", "asr_invalid_result"),
    ],
)
def test_asr_cleanup(
    failure: str, code: str, tmp_path: Path, offline: Mock, storage: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A staging, network or malformed-result error still removes private scratch data."""
    source = tmp_path / "lesson.mp4"
    source.touch()
    monkeypatch.setattr(studio, "ffmpeg_binary", lambda: "ffmpeg")
    monkeypatch.setattr(studio.subprocess, "run", lambda args, **_kwargs: Path(args[-1]).write_bytes(b"audio"))
    if failure == "sign":
        storage.generate_presigned_get_url.return_value = None
    elif failure == "upload":
        storage.upload_file.return_value = False
    elif failure == "submit":
        offline.side_effect = [httpx2.Response(503)]
    elif failure == "timeout":
        monkeypatch.setattr(studio, "_ASR_WAIT_SECONDS", 0)
        offline.side_effect = _asr_responses([])
    elif failure == "failed":
        offline.side_effect = [_asr_responses([])[0], httpx2.Response(200, json={"output": {"task_status": "FAILED"}})]
    else:
        sentence = {"text": "untimed"} if failure == "untimed" else {"begin_time": 1500, "text": "late"}
        offline.side_effect = _asr_responses([sentence])
    with pytest.raises(TrainingCenterError, match=f"^{code}$"):
        studio.generate_captions(source, _KEY, 1500)
    audio, key = storage.upload_file.call_args.args
    assert not audio.exists()
    storage.delete_object.assert_called_once_with(key)


def _questions() -> list[dict[str, Any]]:
    return [
        {"cue": i, "stem": f"如何理解第{i}个要点？", "choices": ["甲", "乙", "丙", "丁"], "correct": i % 4}
        for i in range(20)
    ]


def _reply(questions: list[dict[str, Any]]) -> httpx2.Response:
    content = json.dumps({"questions": questions}, ensure_ascii=False)
    return httpx2.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_quiz_bound_to_exact_source(offline: Mock, storage: Mock) -> None:
    """The model receives no private path, identity or hash and supplies only questions."""
    transcript = _transcript()
    offline.side_effect = [_reply(_questions())]
    bank = studio.generate_quiz(_LESSON, transcript)
    QuizBank.model_validate_json(bank.model_dump_json()).check_source(_LESSON, transcript)
    request = offline.call_args.args[0]
    payload = json.loads(request.content)
    assert payload["model"] == "configured-qwen"
    assert payload["response_format"] == {"type": "json_object"}
    assert request.headers["X-DashScope-WorkSpace"] == "workspace-test"
    prompt = payload["messages"][1]["content"]
    assert _KEY not in prompt and transcript.revision not in prompt and _LESSON not in prompt
    assert json.loads(prompt.splitlines()[-1]) == [21, "课程要点21"]
    assert not storage.mock_calls


@pytest.mark.parametrize(
    "change",
    [
        {"cue": 1},
        {"cue": 22},
        {"stem": "如何理解第1个要点？"},
        {"choices": ["a", "A", "c", "d"]},
        {"correct": 4},
        {"correct": True},
        {"cue": "2"},
        {"unexpected": True},
    ],
)
def test_quiz_rejects_bad_questions(offline: Mock, change: dict[str, Any]) -> None:
    """Run the same source checks as the player plus strict option and index validation."""
    questions = _questions()
    questions[0].update(change)
    offline.side_effect = [_reply(questions)]
    with pytest.raises(TrainingCenterError, match="quiz_invalid_result"):
        studio.generate_quiz(_LESSON, _transcript())


def test_quiz_preflight(offline: Mock) -> None:
    """Reject impossible or mismatched source data before spending any tokens."""
    with pytest.raises(TrainingCenterError, match="quiz_insufficient_cues"):
        studio.generate_quiz(_LESSON, _transcript(19))
    with pytest.raises(TrainingCenterError, match="bad_quiz_source"):
        studio.generate_quiz(_LESSON, replace(_transcript(), revision="invalid"))
    with pytest.raises(TrainingCenterError, match="bad_quiz_source"):
        studio.generate_quiz("invalid", _transcript())
    offline.assert_not_called()


def test_quiz_omitted_cue(offline: Mock) -> None:
    """An in-range citation must also be present in the bounded prompt."""
    transcript = _transcript(200, "a" * 500)
    offline.side_effect = [_reply(_questions())]
    with pytest.raises(TrainingCenterError, match="quiz_invalid_result"):
        studio.generate_quiz(_LESSON, transcript)
    prompt = json.loads(offline.call_args.args[0].content)["messages"][1]["content"]
    indices = [json.loads(line)[0] for line in prompt.splitlines()]
    assert indices[0] == 0 and indices[-1] == 199 and 1 not in indices


def test_quiz_error_codes(offline: Mock) -> None:
    """Distinguish provider failures from malformed or incomplete drafts."""
    transcript = _transcript()
    offline.side_effect = [httpx2.Response(503), httpx2.Response(200, json={}), _reply(_questions()[:-1])]
    for code in ("quiz_generation_failed", "quiz_invalid_result", "quiz_invalid_result"):
        with pytest.raises(TrainingCenterError, match=code):
            studio.generate_quiz(_LESSON, transcript)
