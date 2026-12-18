"""Shared clip output persistence with mocked actor sessions and no COS client."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, Mock, call
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.registry import ClipLesson, ClipLessonChapter, ClipLessonComment, ClipLessonSlice, User
from services.features.clip_lessons import comments, lessons, snapshots, storage
from services.features.clip_lessons.rules import CommentBody, SequenceBody, SliceInput
from services.utils import tencent_cos_client as cos

_ID = "550e8400-e29b-41d4-a716-446655440000"
_PREFIX = f"test/clip-teaching/outputs/7/{_ID}/"
_ADMIN = User(id=1, organization_id=7, role="school_admin")
_TEACHER = User(id=2, organization_id=7, role="teacher")


@pytest.fixture(name="lesson")
def _lesson() -> ClipLesson:
    return ClipLesson(
        id=_ID,
        organization_id=7,
        revision=3,
        source_version=2,
        title="课堂",
        trim_start_ms=0,
        local_video_key=f"clip-lessons/{uuid4()}/video.mp4",
    )


@pytest.fixture(name="db")
def _db(lesson: ClipLesson) -> MagicMock:
    session = MagicMock(spec=AsyncSession)
    session.scalar.return_value = lesson
    session.scalars.return_value = []
    session.execute.return_value = []
    return session


@pytest.fixture(name="put", autouse=True)
def _cos(monkeypatch: pytest.MonkeyPatch) -> Mock:
    upload = Mock(return_value=True)
    monkeypatch.setattr(storage, "uses_local_disk", lambda: False)
    monkeypatch.setattr(cos, "COS_KEY_PREFIX", "test")
    monkeypatch.setattr(cos, "get_cos_client", Mock(side_effect=AssertionError("unexpected network call")))
    monkeypatch.setattr(cos, "upload_bytes", upload)
    return upload


@pytest.mark.asyncio
async def test_split_republishes_observation_with_saved_cut(
    db: MagicMock, lesson: ClipLesson, put: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise the actual split transfer and publish the new anchor with the edited sequence."""
    original = ClipLessonSlice(id=str(uuid4()), start_ms=0, end_ms=800, title="old")
    mark = {"kind": "pin", "x": 0.25, "y": 0.5, "x2": 0, "y2": 0}
    note = ClipLessonComment(
        id=9, user_id=2, body="观察", slice_id=original.id, source_version=2, start_ms=400, tags=["提问"], marks=[mark]
    )
    right = SliceInput(id=uuid4(), title="right", start_ms=400, end_ms=800, split_from=UUID(original.id))
    left = SliceInput(id=UUID(original.id), title="left", start_ms=0, end_ms=400)
    chapter = ClipLessonChapter(id=str(uuid4()), title="章节", start_ms=0)
    saved: list[ClipLessonSlice] = []
    db.add_all.side_effect = saved.extend
    db.scalars.side_effect = [[original], [note], saved, [chapter], [note]]
    detail = {"is_owner": True, "can_manage": True, "url": "not-for-storage"}
    monkeypatch.setattr(lessons, "_detail", AsyncMock(return_value=detail))
    body = SequenceBody(title="剪辑", revision=3, slices=[right, left])
    assert await lessons.save_sequence(db, _ADMIN, _ID, body) == detail
    assert lesson.revision == 4
    db.commit.assert_awaited_once()
    raw, key = put.call_args.args
    assert key == _PREFIX + "shared.json"
    assert put.call_args.kwargs["acl"] == "private" and put.call_args.kwargs["content_type"] == "application/json"
    payload = json.loads(raw)
    assert payload["revision"] == 4 and payload["source_version"] == 2 and payload["title"] == "剪辑"
    assert [item["title"] for item in payload["slices"]] == ["right", "left"]
    assert payload["chapters"] == [{"id": chapter.id, "title": "章节", "start_ms": 0}]
    (anchor,) = payload["comments"]
    assert anchor["slice_id"] == str(right.id) and anchor["tags"] == ["提问"] and anchor["marks"] == [mark]
    assert "can_delete" not in anchor and not detail.keys() & payload.keys()
    assert "video.mp4" not in raw.decode()


@pytest.mark.asyncio
async def test_new_observation_preserves_timing_tags_and_marks(db: MagicMock, lesson: ClipLesson, put: Mock) -> None:
    """Mirror the committed tag and mark data, not the unvalidated request."""
    lesson.finished_revision = lesson.revision
    item = ClipLessonSlice(id=str(uuid4()), start_ms=10, end_ms=500, title="片段")
    db.scalar.side_effect = [None, lesson, item, None, lesson, None, lesson]
    inserted: list[ClipLessonComment] = []
    db.add.side_effect = inserted.append
    db.scalars.side_effect = [[item], [], inserted]
    mark = {"kind": "arrow", "x": 0, "y": 0.5, "x2": 0.2, "y2": 0.9}
    draft = CommentBody.model_validate(
        {
            "slice_id": item.id,
            "source_version": 2,
            "start_ms": 20,
            "end_ms": 200,
            "tags": ["提问", " 提问 "],
            "marks": [mark],
        }
    )
    await comments.add_comment(db, _TEACHER, _ID, draft)
    (note,) = json.loads(put.call_args.args[0])["comments"]
    assert note["tags"] == ["提问"] and note["marks"] == [mark] and note["user_id"] == _TEACHER.id
    assert (note["slice_id"], note["source_version"], note["start_ms"], note["end_ms"]) == (item.id, 2, 20, 200)


@pytest.mark.asyncio
async def test_reply_and_soft_deletes_replace_snapshot(db: MagicMock, put: Mock) -> None:
    """An orphan reply to a deleted root is invisible in both the app and the mirror."""
    root = ClipLessonComment(id=1, lesson_id=_ID, user_id=2, body="root", is_deleted=False)
    reply = ClipLessonComment(id=2, lesson_id=_ID, user_id=2, body="reply", parent_id=1, is_deleted=False)
    orphan = ClipLessonComment(id=3, lesson_id=_ID, user_id=1, body="orphan", parent_id=1, is_deleted=False)
    db.get.side_effect = [root, reply, root]
    db.scalars.side_effect = [[], [], [root, reply], [], [], [root], [], [], [orphan]]
    await comments.add_comment(db, _TEACHER, _ID, CommentBody(parent_id=1, body="reply"))
    await comments.delete_comment(db, _TEACHER, _ID, 2)
    await comments.delete_comment(db, _TEACHER, _ID, 1)
    assert db.commit.await_count == 3 and root.is_deleted and reply.is_deleted
    assert {entry.args[1] for entry in put.call_args_list} == {_PREFIX + "shared.json"}
    first, second, third = [json.loads(entry.args[0])["comments"] for entry in put.call_args_list]
    nested = first[0]["replies"][0]
    assert nested["body"] == "reply" and "can_delete" not in nested
    assert second[0]["replies"] == [] and third == []


@pytest.mark.asyncio
async def test_publish_reads_latest_committed_lesson(db: MagicMock, lesson: ClipLesson, put: Mock) -> None:
    """Recheck visibility and state after the write lock is released, before putting bytes."""

    def latest(query: object) -> ClipLesson:
        db.commit.assert_awaited_once()
        if "pg_advisory" in str(query):
            assert "pg_advisory_xact_lock_shared" in str(query)
        lesson.revision = 5
        return lesson

    db.scalar.side_effect = latest
    await lessons.commit_shared(db, _TEACHER, _ID)
    assert db.scalar.await_count == 2 and json.loads(put.call_args.args[0])["revision"] == 5
    db.scalar.side_effect = [None, None]
    await lessons.commit_shared(db, _TEACHER, _ID)
    put.assert_called_once()


@pytest.mark.asyncio
async def test_failed_transaction_and_local_host_never_use_cos(
    db: MagicMock, put: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uncommitted work cannot leak into COS. Local hosts do not even attempt listing."""
    db.commit.side_effect = SQLAlchemyError("commit failed")
    with pytest.raises(SQLAlchemyError):
        await lessons.commit_shared(db, _ADMIN, _ID)
    db.commit.side_effect = None
    monkeypatch.setattr(storage, "uses_local_disk", lambda: True)
    await lessons.commit_shared(db, _ADMIN, _ID)
    await snapshots.delete_outputs(7, _ID)
    db.begin.assert_not_called()
    put.assert_not_called()


@pytest.mark.asyncio
async def test_mirror_failures_do_not_reject_commits(
    db: MagicMock, put: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    """Even when the mirror is down, clients should not retry a committed comment."""
    put.side_effect = [False, OSError("unavailable")]
    await lessons.commit_shared(db, _ADMIN, _ID)
    await lessons.commit_shared(db, _ADMIN, _ID)
    db.scalars.side_effect = SQLAlchemyError("read failed")
    await lessons.commit_shared(db, _ADMIN, _ID)
    assert db.commit.await_count == 3 and put.call_count == 2
    assert caplog.text.count("Shared snapshot upload failed") == 2 and "Shared snapshot skipped" in caplog.text


@pytest.mark.asyncio
async def test_delete_exact_private_prefix_only(db: MagicMock, monkeypatch: pytest.MonkeyPatch) -> None:
    """The SDK helper lists sibling prefixes too. Skip them and continue past individual failures."""
    files = ["drafts/2.json", "analysis/cues.json", "recording/peaks.json", "shared.json"]
    keys = [_PREFIX + name for name in files]
    outside = [
        _PREFIX.replace("/7/", "/8/") + "shared.json",
        _PREFIX.rstrip("/") + "-other/a.json",
        _PREFIX + "../other/a.json",
        "shared/clip-teaching/catalog.json",
        f"shared/clip-teaching/clip-lessons/{_ID}/video.mp4",
    ]
    listing = Mock(return_value=[{"key": key} for key in keys + outside])
    delete = Mock(side_effect=[False, OSError("unavailable"), True, True])
    source_delete = Mock()
    monkeypatch.setattr(cos, "list_prefix", listing)
    monkeypatch.setattr(cos, "delete_object", delete)
    monkeypatch.setattr(storage, "delete_object", source_delete)
    db.commit.side_effect = SQLAlchemyError("commit failed")
    with pytest.raises(SQLAlchemyError):
        await lessons.delete_lesson(db, _ADMIN, _ID)
    listing.assert_not_called()
    db.commit.side_effect = None
    await lessons.delete_lesson(db, _ADMIN, _ID)
    listing.assert_called_once_with(_PREFIX)
    assert delete.call_args_list == [call(key) for key in keys]
    source_delete.assert_not_called()
    listing.side_effect = OSError("listing failed")
    await snapshots.delete_outputs(7, _ID)
