"""Offline persistence, milestone and playback lease tests for the training center."""

import json
import runpy
from collections.abc import AsyncIterator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest
import pytest_asyncio
from fastapi import HTTPException
from fastapi.openapi.utils import get_openapi
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from alembic import op
from alembic.migration import MigrationContext
from alembic.operations import Operations
from models.domain.auth import User
from models.domain.registry import (
    Base,
    TrainingCenterActivity,
    TrainingCenterChapter,
    TrainingCenterCourse,
    TrainingCenterLesson,
    TrainingCenterWatch,
)
from routers.api import training_center_routes as routes
from services.features.training_center import shared_catalog, store
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.hls_access import HlsPlaylist
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS, OutlineLesson
from tests.training_center_quiz_support import finish_quiz

_START = datetime(2026, 12, 1, tzinfo=UTC)


@pytest_asyncio.fixture(name="db")
async def _local_database(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """Use real ORM transactions against in-memory SQLite and never fetch a remote catalog."""
    monkeypatch.setattr(store, "ensure_shared_catalog", AsyncMock())
    monkeypatch.setattr(store, "publish_outline", Mock())
    monkeypatch.setattr(store, "publish_chapters", Mock())
    monkeypatch.setattr(shared_catalog, "head_object", Mock(return_value=None))
    monkeypatch.setattr(shared_catalog, "get_object_bytes", Mock(return_value=None))
    monkeypatch.setattr(shared_catalog, "upload_bytes", Mock(return_value=False))
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        tables = [table for name, table in Base.metadata.tables.items() if name.startswith("training_center_")]
        Base.metadata.create_all(connection, tables=tables)
    async with AsyncSession(expire_on_commit=False) as session:
        session.sync_session.bind = engine
        settings = await store.ensure_settings(session)
        settings.watch_percent = 90  # Existing VOD setting; shared lessons still require 95%.
        session.add(TrainingCenterCourse(id="course", title="Course", status="published"))
        session.add(
            TrainingCenterLesson(
                id="lesson", course_id="course", title="Lesson", status="published", duration_ms=10_000
            )
        )
        await session.commit()
        yield session
    engine.dispose()


async def _beat(
    db: AsyncSession, seconds: int, position: int, session: str = "session-a", *, release: bool = False
) -> dict[str, Any]:
    """Each request reloads the watch so deduplication cannot rely on object identity."""
    db.expunge_all()
    with patch.object(store, "_now", return_value=_START + timedelta(seconds=seconds)):
        return await store.beat_lesson(
            db, 1, "lesson", author=False, session_id=session, position_ms=position, release=release
        )


@pytest.mark.asyncio
async def test_zgq_outline_is_metadata_only(db: AsyncSession) -> None:
    """The outline adds no watchable media or certificate obligations before publication."""
    first = "7f3a1c2e-4b58-4d1a-9e60-a1c0de000101"
    db.add(TrainingCenterCourse(id=COURSE_ID, title="ZGQ", status="published"))
    db.add(
        TrainingCenterLesson(
            id=first,
            course_id=COURSE_ID,
            title="第1讲01",
            object_key=SECTIONS[0].object_key,
            duration_ms=794_240,
            status="published",
        )
    )
    await db.commit()
    program = await store.list_program(db, 1, author=False)
    courses = {course["id"]: course["lessons"] for course in program["courses"]}
    assert len(courses["course"]) == 1
    outline = courses[COURSE_ID]
    assert len(outline) == len({item["id"] for item in outline}) == 30
    assert len({item["lecture_title"] for item in outline}) == 10
    assert sum(item["duration_ms"] for item in outline) == 29_551_248
    assert outline[0]["id"] == first and outline[0]["has_video"]
    assert outline[0]["title"] == (await store.lesson_detail(db, 1, first, author=False))["title"]
    assert all(not item["has_video"] and item["status"] == "planned" for item in outline[1:])
    with pytest.raises(TrainingCenterError, match="not_found"):
        await store.lesson_detail(db, 1, outline[1]["id"], author=False)
    with patch.object(store, "_active_certificate", return_value=None):
        assert (await store.certificate_status(db, 1))["lesson_total"] == 2

    db.add(
        TrainingCenterLesson(
            id=SECTIONS[1].lesson_id,
            course_id=COURSE_ID,
            title="Updated lesson",
            duration_ms=800_000,
            object_key=SECTIONS[1].object_key,
            status="published",
        )
    )
    await db.commit()
    updated = await store.list_program(db, 1, author=False)
    merged = next(item["lessons"] for item in updated["courses"] if item["id"] == COURSE_ID)
    assert len(merged) == 30
    assert merged[1]["title"] == "Updated lesson" and merged[1]["has_video"]
    assert merged[1]["duration_ms"] == 800_000


async def _reload_catalog(db: AsyncSession, entries: list[tuple[str, int]]) -> None:
    """Exercise the real shared catalog import with a local substitute for its remote source."""
    catalog = {
        "updated_at": "offline",
        "courses": [
            {
                "id": COURSE_ID,
                "title": "ZGQ",
                "summary": "",
                "cover_key": "",
                "sort_order": 0,
                "lessons": [
                    {
                        "id": SECTIONS[index].lesson_id,
                        "title": title,
                        "object_key": SECTIONS[index].object_key,
                        "duration_ms": duration,
                        "sort_order": index,
                    }
                    for index, (title, duration) in enumerate(entries)
                ],
            }
        ],
    }
    shared_catalog.clear_shared_catalog_cache()
    with patch.object(shared_catalog, "load_shared_catalog", return_value=catalog):
        await shared_catalog.ensure_shared_catalog(db)
    shared_catalog.clear_shared_catalog_cache()
    db.expunge_all()


async def _zgq(db: AsyncSession, *, author: bool) -> dict[str, Any]:
    program = await store.list_program(db, 1, author=author)
    courses = {course["id"]: course for course in program["courses"]}
    assert "outline_revision" not in courses["course"]
    if author:
        assert courses[COURSE_ID]["outline_revision"]
    else:
        assert "outline_revision" not in courses[COURSE_ID]
    return courses[COURSE_ID]


def _outline_body(course: dict[str, Any]) -> routes.OutlineBody:
    return routes.OutlineBody(
        revision=course["outline_revision"],
        lessons=[
            OutlineLesson(
                id=row["id"], title=row["title"], duration_ms=row["duration_ms"], lecture_title=row["lecture_title"]
            )
            for row in course["lessons"]
            if "lecture_title" in row
        ],
    )


@pytest.mark.asyncio
async def test_shared_course_round_trip(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    """A cold server and a later refresh use the COS syllabus without sharing watches."""
    first = SECTIONS[0]
    course = {
        "id": COURSE_ID,
        "title": "ZGQ",
        "summary": "",
        "cover_key": "",
        "sort_order": 0,
        "lessons": [
            {
                "id": first.lesson_id,
                "title": first.title,
                "object_key": first.object_key,
                "duration_ms": first.duration_ms,
                "sort_order": 0,
            }
        ],
    }
    remote = json.dumps({"updated_at": "initial", "courses": [course]}).encode()

    def put(payload: bytes, key: str, **kwargs: Any) -> bool:
        nonlocal remote
        assert key == shared_catalog.CATALOG_OBJECT_KEY and kwargs["if_match"] == "version"
        remote = payload
        return True

    monkeypatch.setattr(shared_catalog, "head_object", Mock(return_value={"ETag": "version"}))
    monkeypatch.setattr(shared_catalog, "get_object_bytes", lambda *_, **_kw: remote)
    monkeypatch.setattr(shared_catalog, "upload_bytes", put)
    monkeypatch.setattr(store, "publish_outline", shared_catalog.publish_outline)
    monkeypatch.setattr(store, "publish_chapters", shared_catalog.publish_chapters)
    monkeypatch.setattr(store, "ensure_shared_catalog", shared_catalog.ensure_shared_catalog)
    rows = [
        OutlineLesson(id=s.lesson_id, title=s.title, duration_ms=s.duration_ms, lecture_title=s.heading)
        for s in SECTIONS
    ]
    shared_catalog.publish_outline("", rows, initialize=True)
    shared_catalog.publish_chapters(COURSE_ID, first.lesson_id, [{"title": "Intro", "start_ms": 0}])
    body = _outline_body(await _zgq(db, author=True))
    assert body.lessons == rows
    assert (await _zgq(db, author=False))["lessons"][0]["chapters"][0]["title"] == "Intro"
    db.add(TrainingCenterWatch(user_id=1, lesson_id=first.lesson_id, credited_ms=500, watched_ranges=[[0, 500]]))
    await db.commit()
    body.lessons[0].title = "Renamed"
    revision = await store.save_outline(db, COURSE_ID, body.revision, body.lessons)
    with pytest.raises(TrainingCenterError, match="outline_conflict"):
        shared_catalog.publish_outline(body.revision, rows)
    await store.replace_chapters(db, first.lesson_id, [])
    await store.save_course(db, course_id=COURSE_ID, title="New course", summary="", status="published", sort_order=3)
    saved = json.loads(remote)["courses"][0]
    assert saved["title"] == "New course" and saved["sort_order"] == 3
    assert saved["lessons"][0]["object_key"] == first.object_key
    assert saved["lessons"][0]["title"] == saved["outline"][0]["title"] == "Renamed"
    assert saved["lessons"][0]["chapters"] == [] and b"credited_ms" not in remote
    db.expunge_all()
    assert (await _zgq(db, author=True))["outline_revision"] == revision
    assert (await _zgq(db, author=False))["lessons"][0]["credited_ms"] == 500
    with pytest.raises(TrainingCenterError, match="shared_course"):
        await store.delete_lesson(db, first.lesson_id)
    shared_catalog.clear_shared_catalog_cache()


@pytest.mark.asyncio
async def test_unavailable_catalog_rejects_local_edit(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    """Never report success for an edit other servers would not see."""
    await _reload_catalog(db, [("Original", 10000)])
    body = _outline_body(await _zgq(db, author=True))
    body.lessons[0].title = "Unsaved"
    monkeypatch.setattr(store, "publish_outline", shared_catalog.publish_outline)
    with pytest.raises(TrainingCenterError, match="catalog_unavailable"):
        await store.save_outline(db, COURSE_ID, body.revision, body.lessons)
    assert (await _zgq(db, author=True))["outline_revision"] == body.revision


@pytest.mark.asyncio
async def test_outline_edits_survive_catalog_reload_and_publication(db: AsyncSession) -> None:
    """Only explicit changes override current and future real lesson metadata."""
    await _reload_catalog(db, [("第1讲01.mp4", 900_000), ("Catalog", 800_000)])
    first = SECTIONS[0].lesson_id
    db.add(TrainingCenterLesson(id="extra", course_id=COURSE_ID, title="Extra", status="published"))
    db.add(TrainingCenterChapter(lesson_id=first, title="Chapter", start_ms=250))
    db.add(TrainingCenterWatch(user_id=1, lesson_id=first, credited_ms=5_000, max_position_ms=6_000))
    await db.commit()
    body = _outline_body(await _zgq(db, author=True))
    assert body.lessons[0].title == SECTIONS[0].title
    body.lessons[0].title = " Local title "
    body.lessons[2].title = "Planned title"
    body.lessons[3].duration_ms = 28_800_000
    body.lessons.insert(0, body.lessons.pop(2))
    body.lessons[0].lecture_title = " Introduction "
    body.lessons[1].lecture_title = "Introduction"
    with (
        patch.object(routes, "system_rls_session", return_value=nullcontext(db)),
        patch.object(store, "publish_outline") as publish,
        patch.object(store, "push_shared_course") as push,
        patch.object(store, "upload_bytes") as upload,
    ):
        response = await routes.put_outline(COURSE_ID, body, User(role="expert"))
        publish.assert_called_once_with(body.revision, body.lessons)
        push.assert_not_called()
        upload.assert_not_called()
    db.expunge_all()
    saved = await _zgq(db, author=True)
    assert response == {"revision": saved["outline_revision"]}
    assert response["revision"] != body.revision
    assert len(saved["lessons"]) == 31 and saved["lessons"][-1]["id"] == "extra"
    planned, real = saved["lessons"][:2]
    assert planned["status"] == "planned" and not planned["has_video"] and planned["required_ms"] == 0
    assert planned["title"] == "Planned title" and planned["lecture_title"] == real["lecture_title"] == "Introduction"
    assert real["title"] == "Local title" and real["duration_ms"] == 900_000 and real["sort_order"] == 1
    assert real["credited_ms"] == 5_000 and real["max_position_ms"] == 6_000
    assert real["chapters"][0]["title"] == "Chapter" and real["playback"] == "file"
    assert await db.get(TrainingCenterLesson, planned["id"]) is None
    ids = select(TrainingCenterLesson.id).where(TrainingCenterLesson.course_id == COURSE_ID)
    assert set(await db.scalars(ids)) == {first, SECTIONS[1].lesson_id, "extra"}
    original = await db.get(TrainingCenterLesson, first)
    assert original is not None and original.duration_ms == 900_000 and original.title == "第1讲01.mp4"
    assert original.object_key == SECTIONS[0].object_key and original.sort_order == 0
    await _reload_catalog(
        db, [("Changed", 700_000), ("Revised", 750_000), ("New", 400_000), ("Fourth", 500_000), ("Fifth", 600_000)]
    )
    rows = (await _zgq(db, author=False))["lessons"]
    assert [(row["title"], row["duration_ms"]) for row in rows[:5]] == [
        ("Planned title", 400_000),
        ("Local title", 700_000),
        ("Revised", 750_000),
        ("Fourth", 500_000),
        ("Fifth", 600_000),
    ]
    assert [row["id"] for row in rows[:30]] == [lesson.id for lesson in body.lessons]
    assert all(row["status"] == "published" and row["has_video"] for row in rows[:5])
    assert rows[-1]["id"] == "extra" and "lecture_title" not in rows[-1]
    with pytest.raises(TrainingCenterError, match="outline_conflict"):
        await store.save_outline(db, COURSE_ID, response["revision"], body.lessons)


@pytest.mark.asyncio
async def test_outline_progress_history_and_certificate_use_effective_duration(db: AsyncSession) -> None:
    """Follow an edited lesson through real beats, milestones and the PDF hours gate."""
    await _reload_catalog(db, [("Catalog", 10_000)])
    body = _outline_body(await _zgq(db, author=True))
    first = body.lessons[0]
    first.title = "Edited"
    revision = await store.save_outline(db, COURSE_ID, body.revision, body.lessons)
    with patch.object(store, "_now", side_effect=[_START, _START + timedelta(seconds=10)]):
        await store.beat_lesson(db, 1, first.id, author=False, session_id="a", position_ms=0)
        beat = await store.beat_lesson(db, 1, first.id, author=False, session_id="a", position_ms=11_000, release=True)
    assert beat["video_complete"] and not beat["complete"] and beat["credited_ms"] == beat["resume_ms"] == 10_000
    await finish_quiz(db, first.id)
    detail = await store.lesson_detail(db, 1, first.id, author=False)
    for row in (detail, (await _zgq(db, author=False))["lessons"][0]):
        assert row["title"] == "Edited" and row["lecture_title"] == first.lecture_title
        assert row["duration_ms"] == 10_000
        assert row["required_ms"] == beat["required_ms"] == 9_500
        assert row["complete"]
    assert await store.lesson_media_source(db, first.id, author=False) == (
        SECTIONS[0].object_key,
        10_000,
        "Edited",
    )
    first.title = "Renamed"
    await store.save_outline(db, COURSE_ID, revision, body.lessons)
    await _reload_catalog(db, [("Catalog", 5_000)])
    history = (await store.list_history(db, 1, author=False))["items"]
    assert [event["kind"] for event in history] == ["completed", "started"]
    assert all(event["lesson_title"] == "Renamed" and event["duration_ms"] == 5_000 for event in history)
    replay = await store.beat_lesson(db, 1, first.id, author=False, session_id="b", position_ms=0)
    assert replay["credited_ms"] == 5_000 and replay["required_ms"] == 4_750
    assert replay["watched_ranges"] == [[0, 5_000]]
    saved = await db.get(TrainingCenterWatch, (1, first.id))
    assert saved is not None and saved.watched_ranges == [[0, 10_000]]
    db.add(TrainingCenterWatch(user_id=1, lesson_id="lesson", credited_ms=10_000))
    await db.commit()
    exam = AsyncMock(public_number="cert", holder_name="Teacher", issued_at=_START)
    with (
        patch.object(store, "_active_certificate", return_value=exam),
        patch.object(store, "build_certificate_pdf") as pdf,
    ):
        status = await store.certificate_status(db, 1)
        assert status["ready"] and status["lesson_done"] == status["lesson_total"] == 2
        await store.certificate_pdf(db, 1)
        assert pdf.call_args.kwargs["hours_label"] == "完成学时  0.0"


@pytest.mark.asyncio
async def test_coverage_out_of_order_and_certificate(db: AsyncSession) -> None:
    """Watch minutes 0–5 and 15–20, replay a piece, then finish in the middle."""
    await _reload_catalog(db, [("Catalog", 1_200_000)])
    lesson_id = SECTIONS[0].lesson_id
    db.add(TrainingCenterWatch(user_id=1, lesson_id="lesson", credited_ms=9_000))
    await db.commit()
    seconds = 0

    async def beat(position: int, **kwargs: Any) -> dict[str, Any]:
        nonlocal seconds
        seconds += 15
        db.expunge_all()
        with patch.object(store, "_now", return_value=_START + timedelta(seconds=seconds)):
            return await store.beat_lesson(
                db, 1, lesson_id, author=False, session_id="owner", position_ms=position, **kwargs
            )

    assert (await beat(0))["first_gap_ms"] == 0
    for position in range(15_000, 300_001, 15_000):
        await beat(position)
    jump = await beat(300_000, seek=True, map_target_ms=900_000)
    assert jump["snap_to_ms"] == jump["resume_ms"] == jump["max_position_ms"] == 900_000
    assert jump["credited_ms"] == 300_000
    with (
        patch.object(store, "_now", return_value=_START + timedelta(seconds=seconds + 1)),
        pytest.raises(TrainingCenterError, match="session_held"),
    ):
        await store.beat_lesson(
            db, 1, lesson_id, session_id="other", position_ms=0, author=False, seek=True, map_target_ms=800_000
        )
    assert (await beat(900_000, release=True))["resume_ms"] == 900_000
    assert (await store.lesson_detail(db, 1, lesson_id, author=False))["resume_ms"] == 900_000
    await beat(900_000)
    for position in range(915_000, 1_200_000, 15_000):
        await beat(position)
    ended = await beat(1_199_970)
    released = await beat(1_199_970, release=True)
    for item in (ended, released, await store.lesson_detail(db, 1, lesson_id, author=False)):
        assert item["credited_ms"] == 600_000 and item["required_ms"] == 1_140_000
        assert item["watched_ranges"] == [[0, 300_000], [900_000, 1_200_000]]
        assert item["resume_ms"] == item["first_gap_ms"] == 300_000 and not item["complete"]
    await beat(300_000)
    assert (await beat(700_000, seek=True))["snap_to_ms"] == 300_000
    assert (await beat(950_000, seek=True))["resume_ms"] == 950_000
    assert (await beat(965_000))["credited_ms"] == 600_000
    assert (await beat(300_000, seek=True))["resume_ms"] == 300_000
    with patch.object(store, "_active_certificate", return_value=None) as exam:
        for position in range(315_000, 840_000, 15_000):
            await beat(position)
        assert not (await beat(839_999))["complete"]
        assert not (await store.certificate_status(db, 1))["hours_ready"]
        assert not (await _zgq(db, author=False))["lessons"][0]["complete"]
        done = await beat(840_000)
        assert done["video_complete"] and not done["complete"]
        assert done["watched_ranges"] == [[0, 840_000], [900_000, 1_200_000]]
        assert done["resume_ms"] == 840_000 and done["credited_ms"] == 1_140_000
        assert not (await store.certificate_status(db, 1))["hours_ready"]
        assert [row["kind"] for row in (await store.list_history(db, 1, author=False))["items"]] == ["started"]
        await finish_quiz(db, lesson_id)
        assert (await _zgq(db, author=False))["lessons"][0]["complete"]
        status = await store.certificate_status(db, 1)
        assert status["hours_ready"] and not status["ready"]
        exam.return_value = AsyncMock(public_number="cert", holder_name="Teacher", issued_at=_START)
        with patch.object(store, "build_certificate_pdf") as pdf:
            await store.save_settings(db, certificate_title="Certificate", issuer_name="Author", watch_percent=50)
            await store.certificate_pdf(db, 1)
            assert pdf.call_args.kwargs["hours_label"] == "完成学时  0.3"
    history = (await store.list_history(db, 1, author=False))["items"]
    assert [event["kind"] for event in history] == ["completed", "started"]
    assert history[0]["position_ms"] == 840_000


@pytest.mark.asyncio
async def test_map_segment_windows_and_media_visibility(db: AsyncSession) -> None:
    """Allow initial load, map buffering and distant replay without exposing every skipped segment."""
    await _reload_catalog(db, [("Catalog", 1_500_000)])
    lesson_id = SECTIONS[0].lesson_id
    starts = {f"seg{index:05}.ts": index * 10_000 for index in range(150)}
    playlist = HlsPlaylist("", starts)
    with (
        patch.object(store, "load_hls_playlist", return_value=playlist),
        patch.object(store, "open_hls_segment", return_value=b"ok"),
    ):
        assert await store.open_lesson_segment(db, 1, lesson_id, "seg00000.ts", author=False) == b"ok"
        await store.beat_lesson(
            db, 1, lesson_id, author=False, session_id="a", position_ms=0, seek=True, map_target_ms=907_000
        )
        for index in (0, 90, 100):
            assert await store.open_lesson_segment(db, 1, lesson_id, f"seg{index:05}.ts", author=False) == b"ok"
        for index in (50, 110):
            with pytest.raises(TrainingCenterError, match="ahead"):
                await store.open_lesson_segment(db, 1, lesson_id, f"seg{index:05}.ts", author=False)
        with pytest.raises(TrainingCenterError, match="ahead"):
            await store.open_lesson_segment(db, 2, lesson_id, "seg00090.ts", author=False)
    with pytest.raises(TrainingCenterError, match="no_video"):
        await store.lesson_media_source(db, "lesson", author=False)
    course = await db.get(TrainingCenterCourse, COURSE_ID)
    assert course is not None
    course.status = "draft"
    await db.commit()
    with pytest.raises(TrainingCenterError, match="not_found"):
        await store.lesson_media_source(db, lesson_id, author=False)
    assert (await store.lesson_media_source(db, lesson_id, author=True))[1:] == (1_500_000, "Catalog")


@pytest.mark.asyncio
async def test_outline_route_permissions_and_conflict(db: AsyncSession) -> None:
    """Only authors can save and stale writes must not replace the winning edit."""
    schema = get_openapi(title="Training", version="1", routes=routes.router.routes)
    assert "put" in schema["paths"]["/certification/center/courses/{course_id}/outline"]
    db.add(TrainingCenterCourse(id=COURSE_ID, title="Draft course"))
    await db.commit()
    body = _outline_body(await _zgq(db, author=True))
    body.lessons[0].title = "Winner"
    with patch.object(routes, "system_rls_session", return_value=nullcontext(db)) as session:
        with pytest.raises(HTTPException) as denied:
            await routes.put_outline(COURSE_ID, body, User(role="teacher"))
        assert denied.value.status_code == 403
        session.assert_not_called()
        author = User(role="superadmin")
        with pytest.raises(HTTPException) as unsupported:
            await routes.put_outline("course", body, author)
        assert unsupported.value.status_code == 404
        saved = await routes.put_outline(COURSE_ID, body, author)
        body.lessons[0].title = "Stale"
        with pytest.raises(HTTPException) as stale:
            await routes.put_outline(COURSE_ID, body, author)
        assert (stale.value.status_code, stale.value.detail) == (409, "outline_conflict")
    current = await _zgq(db, author=True)
    assert current["outline_revision"] == saved["revision"] and current["lessons"][0]["title"] == "Winner"
    assert current["status"] == "draft" and all(row["status"] == "planned" for row in current["lessons"])


@pytest.mark.asyncio
async def test_outline_rejects_invalid_rows(db: AsyncSession) -> None:
    """Check exact coverage, contiguous lecture blocks, field lengths and strict duration bounds."""
    await _reload_catalog(db, [("First", 10_000)])
    body = _outline_body(await _zgq(db, author=True))
    original = body.lessons
    invalid = [original[:-1], original + original[:1], [original[1], *original[1:]]]
    for change in (
        {"id": "other"},
        {"title": "  "},
        {"title": "t" * 201},
        {"lecture_title": "  "},
        {"lecture_title": "g" * 201},
        {"lecture_title": f" {original[5].lecture_title} "},
        {"duration_ms": 9_999},
        {"duration_ms": 10_001},
        {"duration_ms": 0},
        {"duration_ms": -1},
        {"duration_ms": 28_800_001},
    ):
        invalid.append([original[0].model_copy(update=change), *original[1:]])
    with patch.object(routes, "system_rls_session", return_value=nullcontext(db)):
        for rows in invalid:
            with pytest.raises(HTTPException) as error:
                await routes.put_outline(COURSE_ID, body.model_copy(update={"lessons": rows}), User(role="expert"))
            assert (error.value.status_code, error.value.detail) == (400, "bad_outline")
    for value in (True, "100", 10.5):
        with pytest.raises(ValidationError):
            OutlineLesson.model_validate({**original[0].model_dump(), "duration_ms": value})
    course = await db.get(TrainingCenterCourse, COURSE_ID)
    assert course is not None and course.outline_overrides is None


def test_outline_migration_preserves_existing_courses() -> None:
    """Run both directions against a pre-existing course in memory."""
    path = Path(__file__).resolve().parents[1] / "alembic/versions/rev_0200_training_center_outline.py"
    revision = runpy.run_path(str(path))
    assert (revision["revision"], revision["down_revision"]) == ("0200", "0199")
    engine = create_engine("sqlite://")
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        conn.exec_driver_sql("CREATE TABLE training_center_courses (title TEXT)")
        conn.exec_driver_sql("INSERT INTO training_center_courses VALUES ('Existing')")
        revision["upgrade"]()
        assert conn.exec_driver_sql("SELECT title, outline_overrides FROM training_center_courses").one() == (
            "Existing",
            None,
        )
        revision["downgrade"]()
        assert conn.exec_driver_sql("SELECT * FROM training_center_courses").one() == ("Existing",)
    engine.dispose()


@pytest.mark.asyncio
async def test_activity_only_moves_with_new_credit(db: AsyncSession) -> None:
    """Idle beats, rejected jumps and rewinds don't create milestones or fake recent activity."""
    fresh = await store.lesson_detail(db, 1, "lesson", author=False)
    assert fresh["last_activity_at"] is None and fresh["resume_ms"] == 0
    assert "watched_ranges" not in fresh and "first_gap_ms" not in fresh
    assert (await _beat(db, 0, 0))["last_activity_at"] is None
    assert (await _beat(db, 1, 0))["last_activity_at"] is None
    assert (await _beat(db, 2, 9_000))["snap_to_ms"] == 0
    assert await store.list_history(db, 1, author=False) == {"items": []}
    first = await _beat(db, 5, 3_000)
    assert first["last_activity_at"] == "2026-12-01T00:00:05+00:00"
    second = await _beat(db, 8, 6_000)
    assert second["last_activity_at"] == "2026-12-01T00:00:08+00:00"
    assert (await _beat(db, 9, 6_000))["last_activity_at"] == second["last_activity_at"]
    rewound = await _beat(db, 10, 1_000)
    program = await store.list_program(db, 1, author=False)
    detail = await store.lesson_detail(db, 1, "lesson", author=False)
    for progress in (rewound, program["courses"][0]["lessons"][0], detail):
        assert progress["resume_ms"] == 1_000
        assert progress["max_position_ms"] == 6_000
        assert progress["credited_ms"] == 6_000
        assert progress["last_activity_at"] == second["last_activity_at"]
    assert await store.list_history(db, 1, author=False) == {
        "items": [
            {
                "course_id": "course",
                "course_title": "Course",
                "lesson_id": "lesson",
                "lesson_title": "Lesson",
                "kind": "started",
                "occurred_at": first["last_activity_at"],
                "position_ms": 3_000,
                "credited_ms": 3_000,
            }
        ]
    }


@pytest.mark.asyncio
async def test_playback_reservation_spans_lessons_but_not_accounts(db: AsyncSession) -> None:
    """A learner can switch after release or expiry; a different learner never has to wait."""
    await _reload_catalog(db, [("Shared", 60_000)])
    first = SECTIONS[0].lesson_id
    await _beat(db, 0, 0)
    with patch.object(store, "_now", return_value=_START + timedelta(seconds=1)):
        with pytest.raises(TrainingCenterError, match="session_held"):
            await store.beat_lesson(db, 1, first, author=False, session_id="other", position_ms=0)
        assert await db.get(TrainingCenterWatch, (1, first)) is None
        await store.beat_lesson(db, 2, first, author=False, session_id="second", position_ms=0)
    await _beat(db, 2, 2_000, release=True)
    with patch.object(store, "_now", return_value=_START + timedelta(seconds=3)):
        await store.beat_lesson(db, 1, first, author=False, session_id="first", position_ms=0)
    with pytest.raises(TrainingCenterError, match="session_held"):
        await _beat(db, 22, 2_000)
    assert (await _beat(db, 23, 2_000))["credited_ms"] == 2_000


@pytest.mark.asyncio
async def test_owner_exit_then_new_session_and_completion(db: AsyncSession) -> None:
    """Credit the final beat, require a fresh anchor, and ignore late exits from the old owner."""
    await _beat(db, 0, 0)
    final = await _beat(db, 5, 5_000, release=True)
    assert final["credited_ms"] == final["resume_ms"] == 5_000
    watch = await db.get(TrainingCenterWatch, (1, "lesson"))
    assert watch is not None and watch.session_id == "" and watch.last_beat_at is None
    anchor = await _beat(db, 6, 6_000, "session-b")
    assert anchor["resume_ms"] == anchor["credited_ms"] == 5_000
    assert anchor["last_activity_at"] == final["last_activity_at"]
    with pytest.raises(TrainingCenterError, match="session_held"):
        await _beat(db, 7, 0, release=True)
    with pytest.raises(TrainingCenterError, match="session_held"):
        await _beat(db, 8, 0)
    assert len((await store.list_history(db, 1, author=False))["items"]) == 1
    complete = await _beat(db, 10, 10_000, "session-b")
    assert complete["credited_ms"] == complete["required_ms"] == 9_000
    assert complete["complete"] is True
    await _beat(db, 11, 10_000, "session-b", release=True)
    await _beat(db, 12, 10_000, "session-b", release=True)
    late = await _beat(db, 13, 1_000, "session-a", release=True)
    assert late["resume_ms"] == 10_000
    items = (await store.list_history(db, 1, author=False))["items"]
    assert [item["kind"] for item in items] == ["completed", "resumed", "started"]
    assert items[0]["occurred_at"] == items[1]["occurred_at"] == complete["last_activity_at"]
    assert items[0]["position_ms"] == 10_000 and items[0]["credited_ms"] == 9_000


@pytest.mark.asyncio
async def test_repeated_session_reanchors_without_another_start(db: AsyncSession) -> None:
    """Keep the credited session marker distinct from the lease cleared on exit."""
    await _beat(db, 0, 0)
    await _beat(db, 4, 4_000, release=True)
    anchor = await _beat(db, 5, 4_000)
    assert anchor["credited_ms"] == anchor["resume_ms"] == 4_000
    await _beat(db, 10, 10_000)
    capped = await _beat(db, 11, 9_000)
    replay = await _beat(db, 12, 10_000)
    assert replay["last_activity_at"] == capped["last_activity_at"] == "2026-12-01T00:00:10+00:00"
    items = (await store.list_history(db, 1, author=False))["items"]
    assert [item["kind"] for item in items] == ["completed", "started"]


@pytest.mark.asyncio
async def test_legacy_watch_has_no_inferred_history(db: AsyncSession) -> None:
    """Clamp old positions to the current duration, but don't treat a lease as activity."""
    db.add(
        TrainingCenterWatch(
            user_id=1,
            lesson_id="lesson",
            credited_ms=5_000,
            max_position_ms=12_000,
            last_position_ms=13_000,
            last_beat_at=_START,
            session_id="session-a",
        )
    )
    await db.commit()
    legacy = await store.lesson_detail(db, 1, "lesson", author=False)
    assert legacy["resume_ms"] == 10_000 and legacy["last_activity_at"] is None
    lesson = await db.get(TrainingCenterLesson, "lesson")
    assert lesson is not None
    lesson.duration_ms = 0
    await db.commit()
    unknown = await store.lesson_detail(db, 1, "lesson", author=False)
    assert unknown["resume_ms"] == 12_000 and not unknown["complete"]
    assert await store.list_history(db, 1, author=False) == {"items": []}
    await _beat(db, 25, 4_000, "session-b")
    await _beat(db, 29, 8_000, "session-b")
    items = (await store.list_history(db, 1, author=False))["items"]
    assert [item["kind"] for item in items] == ["resumed"]


@pytest.mark.asyncio
async def test_history_scopes_before_limiting(db: AsyncSession) -> None:
    """Only the caller's visible lessons count towards the newest five, including for authors."""
    db.add(TrainingCenterCourse(id="draft", title="Draft", status="draft"))
    db.add(TrainingCenterLesson(id="hidden", course_id="course", title="Draft lesson", status="draft"))
    db.add(TrainingCenterLesson(id="nested", course_id="draft", title="Draft course", status="published"))
    for index, lesson in enumerate(["lesson"] * 6 + ["hidden", "nested", "lesson"]):
        db.add(
            TrainingCenterActivity(
                user_id=2 if index == 8 else 1,
                lesson_id=lesson,
                kind="resumed",
                occurred_at=_START + timedelta(seconds=index),
                position_ms=index,
                credited_ms=index,
            )
        )
    await db.commit()
    visible = await store.list_history(db, 1, author=False)
    assert [item["position_ms"] for item in visible["items"]] == [5, 4, 3, 2, 1]
    author = await store.list_history(db, 1, author=True, limit=2)
    assert [item["lesson_id"] for item in author["items"]] == ["nested", "hidden"]


@pytest.mark.asyncio
async def test_certificate_depends_on_watch_and_exam_not_history(db: AsyncSession) -> None:
    """A history record neither replaces the required watch nor grants an exam pass."""
    db.add(
        TrainingCenterActivity(
            user_id=1,
            lesson_id="lesson",
            kind="completed",
            occurred_at=_START,
            position_ms=10_000,
            credited_ms=10_000,
        )
    )
    await db.commit()
    with patch.object(store, "_active_certificate", return_value=None) as exam:
        assert not (await store.certificate_status(db, 1))["hours_ready"]
        await _beat(db, 0, 0)
        await _beat(db, 9, 9_000)
        await db.execute(text("DELETE FROM training_center_activities"))
        status = await store.certificate_status(db, 1)
        assert status["hours_ready"] and not status["ready"]
        exam.return_value = AsyncMock(public_number="cert", holder_name="Teacher")
        assert (await store.certificate_status(db, 1))["ready"]


@pytest.mark.asyncio
async def test_activity_failure_rolls_back_watch(db: AsyncSession) -> None:
    """The clock and the milestone must commit together."""
    await _beat(db, 0, 0)
    await db.execute(
        text("CREATE TRIGGER fail BEFORE INSERT ON training_center_activities BEGIN SELECT RAISE(ABORT, 'fail'); END")
    )
    with pytest.raises(IntegrityError):
        await _beat(db, 4, 4_000)
    await db.rollback()
    watch = await db.get(TrainingCenterWatch, (1, "lesson"))
    assert watch is not None and watch.credited_ms == 0 and watch.last_activity_at is None
    assert await store.list_history(db, 1, author=False) == {"items": []}


def test_history_and_release_route_contract() -> None:
    """Existing beat clients keep their lease, and history requests have bounded page sizes."""
    assert not routes.BeatBody(session_id="session-a", position_ms=100).release
    schema = get_openapi(title="Training", version="1", routes=routes.router.routes)
    params = schema["paths"]["/certification/center/history"]["get"]["parameters"]
    limit = next(param["schema"] for param in params if param["name"] == "limit")
    assert (limit["default"], limit["minimum"], limit["maximum"]) == (5, 1, 50)


def test_activity_migration_preserves_existing_watches() -> None:
    """Run the revision in memory, capturing only PostgreSQL-specific RLS statements."""
    path = Path(__file__).resolve().parents[1] / "alembic/versions/rev_0199_training_center_activity.py"
    revision = runpy.run_path(str(path))
    assert revision["down_revision"] == "0198"
    engine = create_engine("sqlite://")
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        conn.exec_driver_sql("CREATE TABLE training_center_watches (credited_ms INTEGER)")
        conn.exec_driver_sql("INSERT INTO training_center_watches VALUES (5000)")
        with patch.object(op, "execute") as ddl:
            revision["upgrade"]()
        policies = [str(call.args[0]) for call in ddl.call_args_list]
        assert any("ENABLE ROW LEVEL SECURITY" in sql for sql in policies)
        assert any("FORCE ROW LEVEL SECURITY" in sql for sql in policies)
        assert sum("CREATE POLICY" in sql and "rls_is_system_mode()" in sql for sql in policies) == 4
        assert conn.exec_driver_sql("SELECT * FROM training_center_watches").one() == (5000, None, None)
        assert conn.exec_driver_sql("SELECT count(*) FROM training_center_activities").scalar() == 0
        indexes = inspect(conn).get_indexes(TrainingCenterActivity.__tablename__)
        assert any(index["column_names"] == ["user_id", "occurred_at", "id"] for index in indexes)
        revision["downgrade"]()
        assert not inspect(conn).has_table(TrainingCenterActivity.__tablename__)
        assert conn.exec_driver_sql("SELECT * FROM training_center_watches").one() == (5000,)
    engine.dispose()
