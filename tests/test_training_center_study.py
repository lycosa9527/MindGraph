"""Course study content is bound to a visible lesson and its current transcript."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Response

from models.domain.auth import User
from routers.api import training_center_routes as routes
from services.features.training_center import study, study_summaries, transcript
from services.features.training_center.course_storage import course_prefix, lesson_key
from services.features.training_center.errors import TrainingCenterError

_KEY = lesson_key(str(uuid4()), "study-test.mp4")
_RAW = f"""# Example
- 对象：{_KEY}
## 转写

[00:00:01] First
[00:00:01] second

[00:00:04] Third
<!-- zgq-transcript-complete -->""".encode()


@asynccontextmanager
async def _db() -> AsyncIterator[None]:
    yield None


def test_revision_and_cue_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    """One COS fetch per content version, with no loss at duplicate starts."""
    meta = Mock(side_effect=[{"ETag": "one"}, {"ETag": "one"}, {"ETag": "two"}])
    fetch = Mock(side_effect=[_RAW, _RAW.replace(b"First", b"New")])
    monkeypatch.setattr(transcript, "head_object", meta)
    monkeypatch.setattr(transcript, "get_object_bytes", fetch)
    assert transcript.load_transcript("../private.mp4", 5000) is None
    first = transcript.load_transcript(_KEY, 5000)
    assert first and first.cues == (
        transcript.Cue(0, 1000, 4000, "First second"),
        transcript.Cue(1, 4000, 5000, "Third"),
    )
    assert transcript.load_transcript(_KEY, 5000) is first
    new = transcript.load_transcript(_KEY, 5000)
    assert new and new.revision != first.revision
    assert fetch.call_count == 2
    assert fetch.call_args.args == (_KEY.replace(".mp4", ".md"),)


@pytest.mark.parametrize("raw", [_RAW[:-1], b"\xff", _RAW.replace(b":04]", b":00]"), _RAW.replace(b":04]", b":05]")])
def test_invalid_sidecars(raw: bytes) -> None:
    """Never publish a partial file, reversed time or cue beyond the end."""
    assert transcript.parse_transcript(raw, _KEY, 5000) is None
    assert transcript.parse_transcript(_RAW, "other.mp4", 5000) is None


def test_lesson_summaries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never substitute a different lesson or revision, even from a cached document."""
    revision = "a" * 64
    owner = str(uuid4())
    track = transcript.Transcript(revision, (), lesson_key(owner, "intro.mp4"))
    entries = {
        "lesson": {"summary": "  本课通过案例讲解思维训练。  ", "revision": revision},
        "invalid": {"summary": "x" * 401, "revision": revision},
    }
    meta = Mock(return_value={"ETag": "summaries-v1"})
    fetch = Mock(side_effect=[json.dumps(entries).encode(), b"malformed", OSError("unavailable")])
    monkeypatch.setattr(study_summaries, "head_object", meta)
    monkeypatch.setattr(study_summaries, "get_object_bytes", fetch)
    assert (
        study_summaries.load_summary("lesson", replace(track, object_key="shared/training-center/lessons/a.mp4"))
        is None
    )
    meta.assert_not_called()
    assert study_summaries.load_summary("lesson", track) == "本课通过案例讲解思维训练。"
    meta.assert_called_once_with(course_prefix(owner) + "lesson-summaries.json")
    assert study_summaries.load_summary("lesson", replace(track, revision="b" * 64)) is None
    assert study_summaries.load_summary("other", track) is None
    assert study_summaries.load_summary("invalid", track) is None
    assert fetch.call_count == 1
    other = replace(track, object_key=lesson_key(str(uuid4()), "intro.mp4"))
    assert study_summaries.load_summary("lesson", other) is None
    meta.return_value = {"ETag": "summaries-v2"}
    assert study_summaries.load_summary("lesson", track) is None
    assert fetch.call_count == 3


@pytest.mark.asyncio
async def test_lesson_access_and_map_revision(monkeypatch: pytest.MonkeyPatch) -> None:
    """Check visibility before COS; reject old revisions and arbitrary jumps."""
    source = AsyncMock(side_effect=TrainingCenterError("not_found"))
    load = Mock(return_value=transcript.parse_transcript(_RAW, _KEY, 5000))
    monkeypatch.setattr(study, "system_rls_session", _db)
    monkeypatch.setattr(study, "lesson_media_source", source)
    monkeypatch.setattr(study, "load_transcript", load)
    summary = Mock(return_value="本课摘要。")
    monkeypatch.setattr(study, "load_summary", summary)
    monkeypatch.setattr(study, "load_map", Mock(return_value={"spec": {"topic": "Old"}, "anchors": {"branch": 4000}}))
    with pytest.raises(TrainingCenterError, match="not_found"):
        await study.lesson_study("lesson", author=False)
    load.assert_not_called()
    summary.assert_not_called()
    source.side_effect = None
    source.return_value = (_KEY, 5000, "Example")
    data = await study.lesson_study("lesson", author=True)
    assert _KEY not in str(data)
    assert data["map"]["spec"]["topic"] == "Example"
    assert data["cues"][1]["start_ms"] == 4000
    revision = data["revision"]
    summary.assert_called_once_with("lesson", load.return_value)
    assert data["summary"] == "本课摘要。"
    assert await study.map_destination("lesson", revision, "branch", author=True) == 4000
    for version, node in [("old", "branch"), (revision, "unknown")]:
        with pytest.raises(TrainingCenterError, match="stale_map"):
            await study.map_destination("lesson", version, node, author=True)
    load.side_effect = OSError()
    with pytest.raises(TrainingCenterError, match="transcript_unavailable"):
        await study.lesson_study("lesson", author=True)


@pytest.mark.asyncio
async def test_study_and_jump_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    """A blocked role never loads content; only a published anchor reaches the watch clock."""
    fetch = AsyncMock(return_value={"revision": "a" * 64})
    destination = AsyncMock(return_value=7000)
    beat = AsyncMock(return_value={"resume_ms": 7000})
    monkeypatch.setattr(routes, "lesson_study", fetch)
    monkeypatch.setattr(routes, "map_destination", destination)
    monkeypatch.setattr(routes, "beat_lesson", beat)
    monkeypatch.setattr(routes, "system_rls_session", _db)
    response = Response()
    body = routes.MapJumpBody(session_id="playback-session", revision="a" * 64, node_id="branch")
    student = User(id=2, role="student")
    with pytest.raises(HTTPException) as denied:
        await routes.get_study("lesson", response, student)
    assert denied.value.status_code == 403
    with pytest.raises(HTTPException):
        await routes.post_map_jump("lesson", body, student)
    fetch.assert_not_awaited()
    destination.assert_not_awaited()
    teacher = User(id=3, role="teacher")
    await routes.get_study("lesson", response, teacher)
    assert response.headers["cache-control"] == "private, no-store"
    fetch.assert_awaited_once_with("lesson", author=False)
    assert await routes.post_map_jump("lesson", body, teacher) == {"resume_ms": 7000}
    destination.assert_awaited_once_with("lesson", body.revision, "branch", author=False)
    beat.assert_awaited_once_with(
        None,
        3,
        "lesson",
        author=False,
        session_id=body.session_id,
        position_ms=7000,
        release=False,
        seek=True,
        map_target_ms=7000,
    )
    destination.side_effect = TrainingCenterError("stale_map")
    with pytest.raises(HTTPException) as stale:
        await routes.post_map_jump("lesson", body, teacher)
    assert stale.value.status_code == 409
    assert beat.await_count == 1
