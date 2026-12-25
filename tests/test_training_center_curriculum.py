"""Offline generic course outlines: real mirror transactions, conditional in-memory COS writes."""

import json
import re
from collections.abc import AsyncIterator
from contextlib import nullcontext
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.registry import (
    Base,
    TrainingCenterCourse,
    TrainingCenterJob,
    TrainingCenterLesson,
    TrainingCenterWatch,
)
from routers.api import training_center_routes as routes
from services.features.training_center import shared_catalog, store
from services.features.training_center.course_storage import lesson_key
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.shared_catalog import CATALOG_OBJECT_KEY
from services.features.training_center.studio_upload import studio_course
from services.features.training_center.zgq_outline import OutlineLesson
from tests.test_training_center_studio import Bucket

_COURSE, _FIRST, _SECOND, _STAGED = (str(uuid4()) for _ in range(4))


def _catalog() -> dict[str, Any]:
    lessons = [
        {
            "id": key,
            "title": "Original",
            "duration_ms": 5000 + index,
            "object_key": lesson_key(_COURSE, f"{key}.mp4"),
            "sort_order": index,
        }
        for index, key in enumerate((_FIRST, _SECOND, _STAGED))
    ]
    lessons[0]["chapters"] = [{"title": "Start", "start_ms": 0}]
    lessons[2]["status"] = "draft"
    return {"updated_at": "before", "courses": [{"id": _COURSE, "title": "Course", "lessons": lessons}]}


@pytest.fixture(name="bucket")
def _offline(monkeypatch: pytest.MonkeyPatch) -> Bucket:
    bucket = Bucket()
    bucket.objects[CATALOG_OBJECT_KEY] = json.dumps(_catalog()).encode()
    monkeypatch.setattr(shared_catalog, "get_object_bytes", bucket.read)
    monkeypatch.setattr(shared_catalog, "head_object", bucket.head)
    monkeypatch.setattr(shared_catalog, "upload_bytes", bucket.put)
    return bucket


@pytest_asyncio.fixture(name="db")
async def _database(bucket: Bucket) -> AsyncIterator[AsyncSession]:
    """All training tables, including release jobs, without a live database or cloud credentials."""
    assert CATALOG_OBJECT_KEY in bucket.objects
    shared_catalog.clear_shared_catalog_cache()
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        tables = [table for name, table in Base.metadata.tables.items() if name.startswith("training_center_")]
        Base.metadata.create_all(connection, tables=tables)
    async with AsyncSession(expire_on_commit=False) as session:
        session.sync_session.bind = engine
        yield session
    shared_catalog.clear_shared_catalog_cache()
    engine.dispose()


async def _program(db: AsyncSession, *, author: bool = True) -> dict[str, Any]:
    return (await store.list_program(db, 1, author=author))["courses"][0]


def _body(course: dict[str, Any]) -> routes.OutlineBody:
    return routes.OutlineBody(
        revision=course["curriculum_revision"],
        lessons=[
            OutlineLesson(
                id=row["id"],
                title=f" Part {index} ",
                duration_ms=row["duration_ms"],
                lecture_title=" Intro " if index < 2 else "Practice",
            )
            for index, row in enumerate(reversed(course["lessons"]))
        ],
    )


@pytest.mark.asyncio
async def test_edit_and_refresh_curriculum(db: AsyncSession, bucket: Bucket) -> None:
    """Write only outline metadata, preserving catalog changes, drafts and learner history."""
    original = await _program(db)
    assert re.fullmatch("[0-9a-f]{64}", original["curriculum_revision"])
    assert "outline_revision" not in original and "lecture_title" not in original["lessons"][0]
    body = _body(original)
    job = TrainingCenterJob(
        id=_FIRST, course_id=_COURSE, author_id=1, title="Original", sort_order=0, size=64, state="released"
    )
    db.add(job)
    db.add(TrainingCenterWatch(user_id=1, lesson_id=_FIRST, credited_ms=500, watched_ranges=[[0, 500]]))
    await db.commit()
    remote = _catalog()
    remote["courses"][0]["summary"] = "Another edit"
    bucket.objects[CATALOG_OBJECT_KEY] = json.dumps(remote).encode()
    with patch.object(routes, "system_rls_session", return_value=nullcontext(db)):
        with pytest.raises(HTTPException) as denied:
            await routes.put_outline(_COURSE, body, User(role="teacher"))
        assert denied.value.status_code == 403
        result = await routes.put_outline(_COURSE, body, User(role="expert"))
    assert (job.title, job.sort_order, job.version) == ("Part 2", 2, 2)
    assert result["revision"] != body.revision
    saved = json.loads(bucket.objects[CATALOG_OBJECT_KEY])["courses"][0]
    assert saved["summary"] == "Another edit" and "outline" not in saved
    assert [row["id"] for row in saved["lessons"]] == [_STAGED, _SECOND, _FIRST]
    assert [row["sort_order"] for row in saved["lessons"]] == [0, 1, 2]
    assert saved["lessons"][0]["status"] == "draft"
    assert saved["lessons"][-1]["chapters"] == [{"title": "Start", "start_ms": 0}]
    db.expunge_all()
    assert (await _program(db))["curriculum_revision"] == result["revision"]
    learner = await _program(db, author=False)
    assert "outline_revision" not in learner and "curriculum_revision" not in learner
    assert [(row["id"], row["lecture_title"]) for row in learner["lessons"]] == [
        (_SECOND, "Intro"),
        (_FIRST, "Practice"),
    ]
    lesson = await store.lesson_detail(db, 1, _FIRST, author=False)
    assert lesson["lecture_title"] == "Practice" and lesson["credited_ms"] == 500
    assert lesson["quiz_required"] and lesson["required_ms"] == 4750
    with pytest.raises(TrainingCenterError, match="outline_conflict"):
        await store.save_outline(db, _COURSE, body.revision, body.lessons)


@pytest.mark.asyncio
async def test_reject_invalid_curriculum(db: AsyncSession) -> None:
    """The ordered set is exact and labels must form valid contiguous sections."""
    body = _body(await _program(db))
    rows = body.lessons
    invalid = [rows[:-1], rows + rows[:1], [rows[1], *rows[1:]]]
    for change in (
        {"id": str(uuid4())},
        {"title": " "},
        {"duration_ms": 9},
        {"lecture_title": "x" * 201},
        {"lecture_title": "Practice"},
    ):
        invalid.append([rows[0].model_copy(update=change), *rows[1:]])
    with patch.object(shared_catalog, "upload_bytes") as put:
        for edits in invalid:
            with pytest.raises(TrainingCenterError, match="bad_outline"):
                await store.save_outline(db, _COURSE, body.revision, edits)
        put.assert_not_called()
    for count in (0, 201):
        with pytest.raises(ValidationError):
            routes.OutlineBody(revision=body.revision, lessons=rows[:1] * count)


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["duration_ms", "title", "sort_order", "lecture_title", "object_key", "removed"])
async def test_remote_conflict(db: AsyncSession, bucket: Bucket, field: str) -> None:
    """Even the first edit checks changed remote metadata and membership against the author snapshot."""
    body = _body(await _program(db))
    remote = _catalog()
    rows = remote["courses"][0]["lessons"]
    if field == "removed":
        rows.pop()
    elif field == "object_key":
        rows[0][field] = lesson_key(_COURSE, "replacement.mp4")
    else:
        rows[0][field] = 77 if field in {"sort_order", "duration_ms"} else "New"
    raw = json.dumps(remote).encode()
    bucket.objects[CATALOG_OBJECT_KEY] = raw
    with pytest.raises(TrainingCenterError, match="outline_conflict"):
        await store.save_outline(db, _COURSE, body.revision, body.lessons)
    assert bucket.objects[CATALOG_OBJECT_KEY] == raw
    assert (await _program(db))["curriculum_revision"] != body.revision


@pytest.mark.asyncio
async def test_concurrent_outline_winner(db: AsyncSession, bucket: Bucket) -> None:
    """An edit after the COS read cannot be overwritten; the next refresh updates released jobs too."""
    body = _body(await _program(db))
    db.add(
        TrainingCenterJob(
            id=_FIRST, course_id=_COURSE, author_id=1, title="Original", sort_order=0, size=64, state="released"
        )
    )
    await db.commit()
    winner = _catalog()
    winner["courses"][0]["lessons"][0].update(title="Winner", sort_order=4, lecture_title="Remote")
    raw = json.dumps(winner).encode()

    def compete(_payload: bytes, key: str, **kwargs: Any) -> bool:
        assert kwargs["if_match"] == (bucket.head(key) or {})["ETag"]
        bucket.objects[key] = raw
        return False

    with patch.object(shared_catalog, "upload_bytes", side_effect=compete) as put:
        with pytest.raises(TrainingCenterError, match="outline_conflict"):
            await store.save_outline(db, _COURSE, body.revision, body.lessons)
        put.assert_called_once()
    assert bucket.objects[CATALOG_OBJECT_KEY] == raw
    assert (await _program(db))["lessons"][-1]["lecture_title"] == "Remote"
    job = await db.get(TrainingCenterJob, _FIRST)
    assert job and (job.title, job.sort_order, job.version) == ("Winner", 4, 2)


@pytest.mark.asyncio
async def test_retired_drafts_are_not_curriculum_members(db: AsyncSession, bucket: Bucket) -> None:
    """Keep staged CLI drafts editable but never infer catalog membership from a retained object key."""
    await _program(db)
    remote = _catalog()
    remote["courses"][0]["lessons"].pop(1)
    bucket.objects[CATALOG_OBJECT_KEY] = json.dumps(remote).encode()
    shared_catalog.clear_shared_catalog_cache()
    body = _body(await _program(db))
    assert [row.id for row in body.lessons] == [_STAGED, _FIRST]
    _, reserved = await studio_course(db, _COURSE)
    assert reserved == 2
    await store.save_outline(db, _COURSE, body.revision, body.lessons)
    saved = json.loads(bucket.objects[CATALOG_OBJECT_KEY])["courses"][0]
    assert [row["id"] for row in saved["lessons"]] == [_STAGED, _FIRST]
    retired = await db.get(TrainingCenterLesson, _SECOND)
    assert retired and retired.status == "draft"
    bucket.objects[CATALOG_OBJECT_KEY] = b'{"courses":[]}'
    shared_catalog.clear_shared_catalog_cache()
    course = await _program(db)
    assert "curriculum_revision" not in course and not course["lessons"]
    with pytest.raises(TrainingCenterError, match="conflict"):
        await studio_course(db, _COURSE)


@pytest.mark.asyncio
async def test_catalog_failure_never_saves_locally(db: AsyncSession, bucket: Bucket) -> None:
    """A failed conditional write or a lossy remote snapshot cannot advance the local revision."""
    body = _body(await _program(db))
    bucket.block_catalog = True
    with pytest.raises(TrainingCenterError, match="catalog_unavailable"):
        await store.save_outline(db, _COURSE, body.revision, body.lessons)
    bucket.block_catalog = False
    remote = _catalog()
    remote["courses"][0]["lessons"][0]["lecture_title"] = 9
    bucket.objects[CATALOG_OBJECT_KEY] = json.dumps(remote).encode()
    with pytest.raises(TrainingCenterError, match="catalog_unavailable"):
        await store.save_outline(db, _COURSE, body.revision, body.lessons)
    assert (await _program(db))["curriculum_revision"] == body.revision


@pytest.mark.asyncio
async def test_vod_courses_not_editable(db: AsyncSession, bucket: Bucket) -> None:
    """VOD is never a shared curriculum, even when mixed with an existing COS mirror."""
    bucket.objects[CATALOG_OBJECT_KEY] = b'{"courses":[]}'
    db.add(TrainingCenterCourse(id=_COURSE, title="Local"))
    db.add(TrainingCenterLesson(id="vod", course_id=_COURSE, title="Local", vod_media_id="video"))
    await db.commit()
    assert "curriculum_revision" not in await _program(db)
    bucket.objects[CATALOG_OBJECT_KEY] = json.dumps(_catalog()).encode()
    shared_catalog.clear_shared_catalog_cache()
    assert "curriculum_revision" not in await _program(db)
    with pytest.raises(TrainingCenterError, match="not_found"):
        await store.save_outline(db, _COURSE, "0" * 64, [])
