"""Shared training-center catalog: only lesson files under the shared prefix."""

import json
import sys
from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.registry import Base, TrainingCenterCourse, TrainingCenterLesson, TrainingCenterWatch
from models.domain.vod import VodMedia
from scripts.db import publish_training_center_lesson as publisher
from services.features.training_center import shared_catalog, store
from services.features.training_center.course_cover import cover_object_key, cover_type, prepare_cover
from services.features.training_center.course_storage import course_prefix, lesson_key
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.shared_catalog import (
    CATALOG_OBJECT_KEY,
    cover_key_allowed,
    object_key_allowed,
    parse_shared_catalog,
)
from services.features.training_center.zgq_outline import SECTIONS, OutlineLesson
from tests.training_center_quiz_support import quiz_bank

_COURSE = "7f3a1c2e-4b58-4d1a-9e60-a1c0de000001"
_LESSON = "7f3a1c2e-4b58-4d1a-9e60-a1c0de000101"


def test_zgq_sections_keep_distinct_shared_keys() -> None:
    """Each listed cut has one shared key, and the first lesson stays chapter-01."""
    keys = [section.object_key for section in SECTIONS]
    sources = [section.source for section in SECTIONS]
    assert len(keys) == len(set(keys)) == len(sources) == len(set(sources)) == 30
    assert keys[0] == f"shared/training-center/lessons/{_COURSE}/chapter-01.mp4"
    assert SECTIONS[1].object_key == f"shared/training-center/lessons/{_COURSE}/zgq-01-02.mp4"
    assert all(object_key_allowed(key, _COURSE) for key in keys)
    assert publisher.default_object_key(_COURSE, _LESSON) == keys[0]


def test_course_folder_binds_media_and_covers_to_the_catalog_owner() -> None:
    """Two courses can use identical filenames, but cannot reference one another's assets."""
    other = str(uuid4())
    first = lesson_key(_COURSE, "intro.mp4")
    second = lesson_key(other, "intro.mp4")
    cover = cover_object_key(_COURSE, b"sample")
    assert first != second
    assert cover.startswith(course_prefix(_COURSE) + "covers/")
    assert not cover_key_allowed(cover, other)
    assert not object_key_allowed(first, other)
    assert not object_key_allowed("shared/training-center/lessons/chapter-01.mp4", other)
    assert publisher.default_object_key(other, _LESSON) == f"{course_prefix(other)}{_LESSON}.mp4"
    lessons = [
        {"id": str(uuid4()), "title": "Intro", "object_key": key, "duration_ms": 8000} for key in (first, second)
    ]
    course = {"id": other, "title": "Next", "lessons": lessons, "cover_key": cover}
    parsed = parse_shared_catalog(json.dumps({"courses": [course]}).encode())["courses"][0]
    assert not parsed["cover_key"]
    assert [lesson["object_key"] for lesson in parsed["lessons"]] == [second]


def test_publisher_rejects_flat_and_foreign_uploads(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The retired flat path must not be a write target for any course."""
    video = tmp_path / "intro.mp4"
    video.write_bytes(b"sample")
    credentials = Mock(return_value=False)
    monkeypatch.setattr(publisher, "cos_credentials_configured", credentials)
    for key in ("shared/training-center/lessons/intro.mp4", lesson_key(str(uuid4()), "intro.mp4")):
        monkeypatch.setattr(sys, "argv", ["publish", "--file", str(video), "--object-key", key])
        assert publisher.main() == 1
    credentials.assert_not_called()


def test_staged_media_needs_playback_and_quiz_before_release(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Never make a new upload mandatory before learners can finish it."""
    video = tmp_path / "lesson.mp4"
    video.write_bytes(b"sample")
    owner, lesson = str(uuid4()), str(uuid4())
    monkeypatch.setattr(sys, "argv", ["publish", "--course-id", owner, "--lesson-id", lesson, "--file", str(video)])
    monkeypatch.setattr(publisher, "cos_credentials_configured", lambda: True)
    monkeypatch.setattr(publisher, "video_duration_ms", lambda _: 8000)
    monkeypatch.setattr(publisher, "head_object", Mock(return_value=None))
    monkeypatch.setattr(publisher, "get_object_bytes", Mock(return_value=None))
    monkeypatch.setattr(publisher, "upload_file", Mock(return_value=True))
    upload = Mock(return_value=True)
    monkeypatch.setattr(publisher, "upload_bytes", upload)
    assert publisher.main() == 0
    raw = upload.call_args.args[0]
    course = parse_shared_catalog(raw)["courses"][0]
    assert course.get("status") == course["lessons"][0].get("status") == "draft"
    monkeypatch.setattr(sys, "argv", ["publish", "--course-id", owner, "--release-lesson", lesson])
    monkeypatch.setattr(shared_catalog, "head_object", Mock(return_value={"ETag": "original"}))
    monkeypatch.setattr(shared_catalog, "get_object_bytes", Mock(return_value=raw))
    release = Mock(return_value=True)
    monkeypatch.setattr(shared_catalog, "upload_bytes", release)
    monkeypatch.setattr(publisher, "load_quiz", Mock(side_effect=ValueError("Missing quiz")))
    assert publisher.main() == 1
    monkeypatch.setattr(
        publisher,
        "get_object_bytes",
        Mock(return_value=b'#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:8.0,\nseg00000.ts\n'),
    )
    monkeypatch.setattr(publisher, "head_object", Mock(return_value={"Content-Length": 16}))
    assert publisher.main() == 1
    release.assert_not_called()
    monkeypatch.setattr(publisher, "load_quiz", Mock(return_value=quiz_bank(lesson)))
    assert publisher.main() == 0
    assert release.call_args.kwargs["if_match"] == "original"
    result = parse_shared_catalog(release.call_args.args[0])["courses"][0]
    assert result.get("status") == "draft" and result["lessons"][0].get("status") == "published"


@pytest.mark.parametrize("name", ["../a.mp4", "...mp4", "x/y.mp4", "x%2Fy.mp4", "x?.mp4", "covers.mp4"])
def test_reject_unsafe_lesson_basenames(name: str) -> None:
    """Only a single unambiguous filename can define an HLS directory."""
    with pytest.raises(ValueError):
        lesson_key(_COURSE, name)
    assert not object_key_allowed(course_prefix(_COURSE) + name)


def test_lesson_limit_is_per_course() -> None:
    """A seventh 30-lesson course is not truncated by other courses' lesson counts."""
    courses = []
    for _ in range(7):
        owner = str(uuid4())
        lessons = [
            {"id": str(uuid4()), "title": "Same", "object_key": lesson_key(owner, f"{n}.mp4"), "duration_ms": 5000}
            for n in range(30)
        ]
        courses.append({"id": owner, "title": "Same", "lessons": lessons})
    catalog = parse_shared_catalog(json.dumps({"courses": courses}).encode())
    assert [len(item["lessons"]) for item in catalog["courses"]] == [30] * 7


def test_shared_lesson_key_stays_in_the_training_prefix() -> None:
    """A catalog cannot presign backups or walk out of the shared folder."""
    assert not object_key_allowed("shared/training-center/lessons/chapter-01.mp4")
    assert not object_key_allowed(CATALOG_OBJECT_KEY)
    assert not object_key_allowed("shared/roadmap/product_roadmap.json")
    assert not object_key_allowed("shared/training-center/../roadmap/secret.mp4")
    assert not object_key_allowed("backups/mindgraph/chapter-01.mp4")
    assert not object_key_allowed("shared/training-center/covers/chapter-01.mp4")


def test_catalog_requires_distinct_published_identities() -> None:
    """Do not mirror ambiguous course IDs, lesson IDs or media references."""
    first, second = SECTIONS[:2]
    original = {"id": first.lesson_id, "title": first.title, "object_key": first.object_key}
    other = {"id": second.lesson_id, "title": second.title, "object_key": second.object_key}
    for override in ({"id": first.lesson_id}, {"object_key": first.object_key}):
        row = {"id": _COURSE, "title": "Shared", "lessons": [original, {**other, **override}]}
        assert not parse_shared_catalog(json.dumps({"courses": [row]}).encode())["courses"]
    courses = [{"id": _COURSE, "title": "Shared", "lessons": [item]} for item in (original, other)]
    assert not parse_shared_catalog(json.dumps({"courses": courses}).encode())["courses"]


def test_catalog_keeps_a_playable_lesson_and_drops_a_foreign_key() -> None:
    """Chapter 01 stays. A key outside the shared folder does not."""
    raw = (
        '{"updated_at":"2026-12-17T00:00:00Z","courses":[{"id":"%s","title":"示范课程",'
        '"summary":"","sort_order":0,"lessons":['
        '{"id":"%s","title":"第1讲01","object_key":"%s",'
        '"duration_ms":794241,"sort_order":0},'
        '{"id":"7f3a1c2e-4b58-4d1a-9e60-a1c0de000102","title":"other",'
        '"object_key":"documents/mindgraph/secret.mp4","duration_ms":1,"sort_order":1}'
        "]}]}" % (_COURSE, _LESSON, SECTIONS[0].object_key)
    ).encode()
    catalog = parse_shared_catalog(raw)
    assert catalog["updated_at"] == "2026-12-17T00:00:00Z"
    assert len(catalog["courses"]) == 1
    lessons = catalog["courses"][0]["lessons"]
    assert len(lessons) == 1
    assert lessons[0]["id"] == _LESSON
    assert lessons[0]["duration_ms"] == 794241
    assert catalog["courses"][0]["cover_key"] == ""
    assert not parse_shared_catalog(b"not-json")["courses"]


def test_cover_key_stays_in_the_covers_folder() -> None:
    """A cover is an image under the shared covers folder."""
    key = "shared/training-center/covers/7f3a1c2e-4b58-4d1a-9e60-a1c0de000001.jpg"
    assert not cover_key_allowed(key)
    assert cover_key_allowed(f"{course_prefix(_COURSE)}covers/intro.jpg")
    assert not cover_key_allowed("shared/training-center/lessons/chapter-01.mp4")
    assert not cover_key_allowed("shared/training-center/covers/../secret.jpg")
    with pytest.raises(TrainingCenterError, match="bad_cover"):
        prepare_cover(b"\xff\xd8\xff" + b"a" * 16)
    with pytest.raises(TrainingCenterError, match="not_found"):
        cover_type(b"not-an-image")


@pytest.mark.parametrize("format_name", ["JPEG", "PNG", "WEBP"])
def test_cover_publication_uses_only_decoded_pixels(format_name: str) -> None:
    """All accepted formats normalize to a bounded, versioned WebP cover."""
    source = BytesIO()
    Image.new("RGB", (2048, 128), "green").save(source, format_name)
    assert cover_type(source.getvalue()) == f"image/{format_name.lower()}"
    content = prepare_cover(source.getvalue() + b"not part of the image")
    assert cover_type(content) == "image/webp" and b"not part of the image" not in content
    assert cover_key_allowed(cover_object_key(_COURSE, content))
    with Image.open(BytesIO(content)) as result:
        assert result.width == 1920


@pytest_asyncio.fixture(name="db")
async def _database(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """Use a fresh local mirror and keep all object storage offline."""
    shared_catalog.clear_shared_catalog_cache()
    monkeypatch.setattr(shared_catalog, "get_object_bytes", Mock(return_value=None))
    monkeypatch.setattr(shared_catalog, "head_object", Mock(return_value=None))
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
        yield session
    shared_catalog.clear_shared_catalog_cache()
    engine.dispose()


def _course(owner: str, *ids: str) -> dict[str, Any]:
    return {
        "id": owner,
        "title": "Shared",
        "lessons": [
            {"id": key, "title": "Lesson", "object_key": lesson_key(owner, f"{key}.mp4"), "duration_ms": 1000}
            for key in ids
        ],
    }


async def _refresh(db: AsyncSession, payload: object) -> None:
    """Apply a new object without flushing the previously applied snapshot."""
    with (
        patch.object(shared_catalog, "_CACHE_SECONDS", 0),
        patch.object(shared_catalog, "get_object_bytes", return_value=json.dumps(payload).encode()),
    ):
        await shared_catalog.ensure_shared_catalog(db)
    db.expunge_all()


@pytest.mark.asyncio
async def test_unstamped_removals_and_republication(db: AsyncSession) -> None:
    """Retire only shared rows, retaining the watch and quiz even after an explicit empty snapshot."""
    owner, other, first, second, third = (str(uuid4()) for _ in range(5))
    db.add(TrainingCenterCourse(id="local", title="Local", status="published"))
    db.add(TrainingCenterLesson(id="vod", course_id="local", title="VOD", status="published", duration_ms=1000))
    await db.commit()
    original = {"courses": [_course(owner, first, second), _course(other, third)]}
    await _refresh(db, original)
    db.add(TrainingCenterWatch(user_id=1, lesson_id=second, credited_ms=950, watched_ranges=[[0, 950]], quiz_score=0))
    await db.commit()
    remaining = _course(owner, first)
    remaining["title"] = "Edited"
    await _refresh(db, {"courses": [remaining]})
    assert await db.scalar(select(TrainingCenterCourse.title).where(TrainingCenterCourse.id == owner)) == "Edited"
    remaining["title"] = "Edited again"
    await _refresh(db, {"courses": [remaining]})
    assert await db.scalar(select(TrainingCenterCourse.title).where(TrainingCenterCourse.id == owner)) == "Edited again"
    published = select(TrainingCenterLesson.id).where(TrainingCenterLesson.status == "published")
    assert set(await db.scalars(published)) == {first, "vod"}
    visible = select(TrainingCenterCourse.id).where(TrainingCenterCourse.status == "published")
    assert set(await db.scalars(visible)) == {owner, "local"}
    await _refresh(db, {"courses": []})
    assert list(await db.scalars(visible)) == ["local"]
    assert list(await db.scalars(published)) == ["vod"]
    await _refresh(db, original)
    assert set(await db.scalars(published)) == {first, second, third, "vod"}
    detail = await store.lesson_detail(db, 1, second, author=False)
    assert detail["complete"] and detail["quiz_score"] == 0 and detail["watched_ranges"] == [[0, 950]]


@pytest.mark.asyncio
async def test_partial_snapshots_cannot_retire_missing_rows(db: AsyncSession) -> None:
    """A rejected course, lesson, or entire object must not look like an intentional removal."""
    owner, first, second = (str(uuid4()) for _ in range(3))
    await _refresh(db, {"courses": [_course(owner, first, second)]})
    partial = _course(owner, first, second)
    partial["lessons"][1]["object_key"] = "invalid.mp4"
    for payload in (None, {}, {"courses": "oops"}, {"courses": [partial]}, {"courses": [_course(owner, first), {}]}):
        await _refresh(db, payload)
        published = select(TrainingCenterLesson.id).where(TrainingCenterLesson.status == "published")
        assert set(await db.scalars(published)) == {first, second}
    await _refresh(db, {"courses": [_course(owner, first)]})
    assert list(await db.scalars(published)) == [first]


@pytest.mark.asyncio
async def test_local_course_does_not_publish_to_shared_catalog(db: AsyncSession) -> None:
    """Local course edits and cover references do not require a catalog, even when COS is unavailable."""
    local = await store.save_course(db, course_id=None, title="Local", summary="", status="draft", sort_order=0)
    with (
        patch.object(store, "push_shared_course") as push,
        patch.object(store, "upload_bytes", return_value=True),
        patch.object(store, "prepare_cover", return_value=b"cover"),
    ):
        await store.save_course(db, course_id=local, title="Edited", summary="", status="published", sort_order=1)
        await store.save_course_cover(db, local, b"cover")
        push.assert_not_called()
    saved = await db.get(TrainingCenterCourse, local)
    assert saved and saved.title == "Edited" and saved.cover_key
    owner = str(uuid4())
    await _refresh(db, {"courses": [_course(owner, str(uuid4()))]})
    with pytest.raises(TrainingCenterError, match="catalog_unavailable"):
        await store.save_course(db, course_id=owner, title="Edit", summary="", status="draft", sort_order=0)
    with pytest.raises(TrainingCenterError, match="shared_course"):
        await store.delete_course(db, owner)


@pytest.mark.asyncio
async def test_vod_drafts_can_be_incomplete_but_publication_requires_media_and_duration(db: AsyncSession) -> None:
    """Validate the resolved VOD length before changing a draft or inserting a published row."""
    owner = await store.save_course(db, course_id=None, title="Local", summary="", status="published", sort_order=0)

    async def save(status: str, media: str, length: int, lesson: str | None = None) -> str:
        return await store.save_lesson(
            db,
            course_id=owner,
            title="Video",
            vod_media_id=media,
            duration_ms=length,
            status=status,
            sort_order=0,
            lesson_id=lesson,
        )

    draft = await save("draft", "", 0)
    with pytest.raises(TrainingCenterError, match="no_video"):
        await save("published", "   ", 1000)
    media = VodMedia(id="vod", duration_ms=None)
    with patch.object(store, "_resolve_media", AsyncMock(return_value=media)):
        await save("draft", "vod", 0, draft)
        with pytest.raises(TrainingCenterError, match="bad_duration"):
            await save("published", "vod", 0, draft)
        saved = await db.get(TrainingCenterLesson, draft)
        assert saved and saved.status == "draft"
        media.duration_ms = 1200
        await save("published", "vod", 0, draft)
        assert saved.status == "published" and saved.duration_ms == 1200


def test_outline_cannot_overwrite_new_remote_cut() -> None:
    """A stale duration must be refused even if the first shared outline has not been saved yet."""
    rows = [
        OutlineLesson(id=s.lesson_id, title=s.title, duration_ms=s.duration_ms, lecture_title=s.heading)
        for s in SECTIONS
    ]
    raw = json.dumps({"courses": [_course(_COURSE, _LESSON)]}).encode()
    with (
        patch.object(shared_catalog, "head_object", return_value={"ETag": "etag"}),
        patch.object(shared_catalog, "get_object_bytes", return_value=raw),
        patch.object(shared_catalog, "upload_bytes") as put,
        pytest.raises(TrainingCenterError, match="outline_conflict"),
    ):
        shared_catalog.publish_outline("old", rows)
    put.assert_not_called()
