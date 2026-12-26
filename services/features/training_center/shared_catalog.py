"""
Shared training-center catalog on COS.

The key is ``shared/training-center/catalog.json``. It is not passed through
``cos_feature_prefix``, so dev, test, and production read the same courses.
Course files live under ``shared/training-center/lessons/<course-uuid>/``. Playback uses the
HLS folder beside each MP4. Watch clocks stay in each server's database.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from threading import Lock
from typing import Any, NotRequired, Optional, TypedDict

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.training_center import (
    STATUS_DRAFT,
    STATUS_PUBLISHED,
    TrainingCenterChapter,
    TrainingCenterCourse,
    TrainingCenterJob,
    TrainingCenterLesson,
)
from services.features.training_center.course_storage import (
    SHARED_PREFIX,
    cover_key_allowed,
    media_course_id,
)
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.validate import clean_chapters, clean_duration_ms, clean_status, clean_title
from services.features.training_center.zgq_outline import (
    COURSE_ID,
    OutlineLesson,
    clean_outline,
    outline_revision,
)
from services.utils.tencent_cos_client import get_object_bytes, head_object, upload_bytes

logger = logging.getLogger(__name__)

CATALOG_OBJECT_KEY = f"{SHARED_PREFIX}catalog.json"
_MAX_BYTES = 1024 * 1024
_MAX_COURSES = 40
MAX_LESSONS = 200
_CACHE_SECONDS = 30.0


class SharedLesson(TypedDict):
    """One video every server can play."""

    id: str
    title: str
    object_key: str
    duration_ms: int
    sort_order: int
    lecture_title: NotRequired[str]
    chapters: NotRequired[list[dict[str, Any]]]
    status: NotRequired[str]


class SharedCourse(TypedDict):
    """A course shell. Lessons point at shared object keys."""

    id: str
    title: str
    summary: str
    cover_key: str
    sort_order: int
    lessons: list[SharedLesson]
    outline: NotRequired[list[dict[str, Any]]]
    status: NotRequired[str]


class SharedCatalog(TypedDict):
    """Catalog payload stored at ``CATALOG_OBJECT_KEY``."""

    updated_at: str
    courses: list[SharedCourse]
    partial: NotRequired[bool]


class _CatalogCache:
    """Keep the last applied snapshot, including catalogs without a timestamp."""

    __slots__ = ("applied", "payload", "stored_at")

    def __init__(self) -> None:
        self.payload: Optional[SharedCatalog] = None
        self.stored_at = 0.0
        self.applied: SharedCatalog | None = None


_CACHE = _CatalogCache()
_FETCH_LOCK = Lock()
_LOCK = asyncio.Lock()


def clear_shared_catalog_cache() -> None:
    """Drop the in-process copy. Tests start from an empty cache."""
    with _FETCH_LOCK:
        _CACHE.payload = None
        _CACHE.stored_at = 0.0
        _CACHE.applied = None


def empty_shared_catalog() -> SharedCatalog:
    """An unavailable object is not an authoritative empty list."""
    return {"updated_at": "", "courses": [], "partial": True}


def object_key_allowed(object_key: str, course_id: str | None = None) -> bool:
    """Reject unscoped files and references to media owned by a different course."""
    owner = media_course_id(object_key)
    return owner is not None and (course_id is None or course_id == owner)


def _uuid(value: object) -> str:
    if not isinstance(value, str):
        return ""
    try:
        return str(uuid.UUID(value))
    except ValueError:
        return ""


def _order(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    if value < 0 or value > 1000:
        return 0
    return value


def _lesson(row: object, course_id: str) -> SharedLesson | None:
    if not isinstance(row, dict):
        return None
    lesson_id = _uuid(row.get("id"))
    title = str(row.get("title", "")).strip()
    object_key = str(row.get("object_key", "")).strip()
    duration = row.get("duration_ms", 0)
    if not lesson_id or not title or len(title) > 200 or not object_key_allowed(object_key, course_id):
        return None
    if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
        return None
    try:
        duration_ms = clean_duration_ms(duration)
    except TrainingCenterError:
        return None
    lesson: SharedLesson = {
        "id": lesson_id,
        "title": title,
        "object_key": object_key,
        "duration_ms": duration_ms,
        "sort_order": _order(row.get("sort_order", 0)),
    }
    if "lecture_title" in row:
        if course_id == COURSE_ID or not isinstance(row["lecture_title"], str):
            raise TrainingCenterError("bad_outline")
        lesson["lecture_title"] = clean_title(row["lecture_title"])
    if "status" in row:
        lesson["status"] = clean_status(str(row["status"]))
    if "chapters" in row:
        chapters = row["chapters"]
        if not isinstance(chapters, list) or not all(isinstance(item, dict) for item in chapters):
            raise TrainingCenterError("bad_chapters")
        lesson["chapters"] = [{"title": title, "start_ms": ms} for title, ms in clean_chapters(chapters)]
    return lesson


def _course(row: object) -> SharedCourse | None:
    if not isinstance(row, dict):
        return None
    course_id = _uuid(row.get("id"))
    title = str(row.get("title", "")).strip()
    summary = str(row.get("summary", "")).strip()
    raw_cover = str(row.get("cover_key", "")).strip()
    if not course_id or not title or len(title) > 200 or len(summary) > 2000:
        return None
    cover_key = raw_cover if cover_key_allowed(raw_cover, course_id) else ""
    lessons: list[SharedLesson] = []
    raw_lessons = row.get("lessons", [])
    if not isinstance(raw_lessons, list):
        return None
    for item in raw_lessons:
        lesson = _lesson(item, course_id)
        if lesson is not None:
            lessons.append(lesson)
    if not lessons:
        return None
    course: SharedCourse = {
        "id": course_id,
        "title": title,
        "summary": summary,
        "cover_key": cover_key,
        "sort_order": _order(row.get("sort_order", 0)),
        "lessons": lessons,
    }
    if "status" in row:
        course["status"] = clean_status(str(row["status"]))
    if "outline" in row:
        if course_id != COURSE_ID or not isinstance(row["outline"], list):
            raise TrainingCenterError("bad_outline")
        course["outline"] = clean_outline([OutlineLesson.model_validate(item) for item in row["outline"]])
    return course


def _lossless_course(raw: dict[str, Any], course: SharedCourse) -> bool:
    """Only omitted optional defaults may differ when reconciling absent IDs."""
    source = {"summary": "", "cover_key": "", "sort_order": 0, **raw}
    source["lessons"] = [
        {"sort_order": 0, **lesson} if isinstance(lesson, dict) else lesson for lesson in raw["lessons"]
    ]
    return source == course


def parse_shared_catalog(raw: bytes) -> SharedCatalog:
    """Read a catalog object. Bad rows are left out."""
    if len(raw) > _MAX_BYTES:
        return empty_shared_catalog()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        return empty_shared_catalog()
    if not isinstance(payload, dict) or not isinstance(payload.get("courses"), list):
        return empty_shared_catalog()
    updated = str(payload.get("updated_at", "")).strip()[:40]
    partial = payload.get("updated_at", "") != updated or bool(payload.keys() - {"updated_at", "courses"})
    raw_courses = payload["courses"]
    courses: list[SharedCourse] = []
    if len(raw_courses) > _MAX_COURSES:
        return empty_shared_catalog()
    for row in raw_courses:
        try:
            course = _course(row)
        except (TrainingCenterError, ValueError):
            logger.warning("[TrainingCenter] Invalid shared course metadata; retaining the previous mirror")
            course = None
        if course is None:
            partial = True
            continue
        if len(course["lessons"]) > MAX_LESSONS:
            return empty_shared_catalog()
        if not _lossless_course(row, course):
            partial = True
        courses.append(course)
    lessons = [item for course in courses for item in course["lessons"]]
    if (
        len({course["id"] for course in courses}) != len(courses)
        or len({lesson["id"] for lesson in lessons}) != len(lessons)
        or len({lesson["object_key"] for lesson in lessons}) != len(lessons)
    ):
        logger.warning("[TrainingCenter] Ambiguous catalog identities; retaining previous mirror")
        return empty_shared_catalog()
    catalog: SharedCatalog = {"updated_at": updated, "courses": courses}
    if partial:
        catalog["partial"] = True
    return catalog


def load_shared_catalog() -> SharedCatalog:
    """The shared catalog, cached briefly so a page load does not hit COS twice."""
    with _FETCH_LOCK:
        now = time.monotonic()
        if _CACHE.payload is not None and now - _CACHE.stored_at < _CACHE_SECONDS:
            return _CACHE.payload
        raw = get_object_bytes(CATALOG_OBJECT_KEY, max_bytes=_MAX_BYTES + 1, log_prefix="[TrainingCenter]")
        catalog = empty_shared_catalog() if not raw else parse_shared_catalog(raw)
        # Compare the full content once per refresh, not on each HLS segment.
        if _CACHE.payload is None or _CACHE.payload != catalog:
            _CACHE.payload = catalog
        _CACHE.stored_at = now
        return _CACHE.payload


def _apply_course(row: TrainingCenterCourse, course: SharedCourse) -> None:
    row.title = course["title"]
    row.summary = course["summary"]
    row.status = course.get("status", STATUS_PUBLISHED)
    row.sort_order = course["sort_order"]
    row.cover_key = course["cover_key"] or None
    if "outline" in course:
        row.outline_overrides = course["outline"]


def _apply_lesson(row: TrainingCenterLesson, course_id: str, lesson: SharedLesson) -> None:
    row.course_id = course_id
    row.title = lesson["title"]
    row.object_key = lesson["object_key"]
    row.duration_ms = lesson["duration_ms"]
    row.status = lesson.get("status", STATUS_PUBLISHED)
    row.sort_order = lesson["sort_order"]


async def mirror_curriculum(
    db: AsyncSession, course: TrainingCenterCourse, lessons: list[SharedLesson], *, partial: bool = False
) -> None:
    """Track catalog membership even for ungrouped drafts; retired lessons keep their watch rows."""
    by_id = {lesson["id"]: lesson for lesson in lessons}
    patches: list[dict[str, str | int]] = []
    for lesson in lessons:
        patch: dict[str, str | int] = {"id": lesson["id"]}
        if "lecture_title" in lesson:
            patch["lecture_title"] = lesson["lecture_title"]
        patches.append(patch)
    if partial:
        patches.extend(item for item in course.outline_overrides or [] if item["id"] not in by_id)
    course.outline_overrides = patches
    jobs = select(TrainingCenterJob).filter_by(course_id=course.id, state="released")
    for job in await db.scalars(jobs):
        row = by_id.get(job.id)
        if row and (job.title, job.sort_order) != (row["title"], row["sort_order"]):
            job.title, job.sort_order = row["title"], row["sort_order"]
            job.version += 1


async def mirror_chapters(db: AsyncSession, lesson_id: str, chapters: list[dict[str, Any]]) -> None:
    """Keep unchanged chapter identities on a refresh; never touch personal progress."""
    stmt = select(TrainingCenterChapter).where(TrainingCenterChapter.lesson_id == lesson_id)
    current = (await db.scalars(stmt.order_by(TrainingCenterChapter.sort_order))).all()
    if [{"title": row.title, "start_ms": row.start_ms} for row in current] == chapters:
        return
    await db.execute(delete(TrainingCenterChapter).where(TrainingCenterChapter.lesson_id == lesson_id))
    for index, chapter in enumerate(chapters):
        db.add(TrainingCenterChapter(lesson_id=lesson_id, sort_order=index, **chapter))


async def is_shared_course(db: AsyncSession, course_id: str) -> bool:
    """Retired mirrors still own their lesson keys and learner history."""
    shared = select(TrainingCenterLesson.id).where(
        TrainingCenterLesson.course_id == course_id, TrainingCenterLesson.object_key != ""
    )
    return course_id == COURSE_ID or await db.scalar(shared.limit(1)) is not None


async def _retire_missing(db: AsyncSession, courses: list[SharedCourse]) -> None:
    """Hide removed media without cascading a delete into watches or activities."""
    shared = TrainingCenterLesson.object_key != ""
    course_ids = [course["id"] for course in courses]
    lesson_ids = [lesson["id"] for course in courses for lesson in course["lessons"]]
    await db.execute(
        update(TrainingCenterLesson)
        .where(shared, TrainingCenterLesson.id.not_in(lesson_ids), TrainingCenterLesson.status != STATUS_DRAFT)
        .values(status=STATUS_DRAFT)
    )
    missing = select(TrainingCenterCourse).where(
        TrainingCenterCourse.id.in_(select(TrainingCenterLesson.course_id).where(shared)),
        TrainingCenterCourse.id.not_in(course_ids),
    )
    for retired in await db.scalars(missing):
        retired.status = STATUS_DRAFT
        if retired.id != COURSE_ID:
            retired.outline_overrides = []


async def _upsert(db: AsyncSession, catalog: SharedCatalog) -> bool:
    for course in catalog["courses"]:
        course_row = await db.get(TrainingCenterCourse, course["id"], with_for_update=True, populate_existing=True)
        if course_row is None:
            course_row = TrainingCenterCourse(id=course["id"], title=course["title"])
            db.add(course_row)
            await db.flush()
        _apply_course(course_row, course)
        if course_row.id != COURSE_ID:
            await mirror_curriculum(db, course_row, course["lessons"], partial=bool(catalog.get("partial")))
        for lesson in course["lessons"]:
            lesson_row = await db.get(TrainingCenterLesson, lesson["id"])
            if lesson_row is not None and lesson_row.course_id != course["id"]:
                logger.warning("[TrainingCenter] Refusing to move an existing lesson between courses")
                await db.rollback()
                return False
            if lesson_row is None:
                lesson_row = TrainingCenterLesson(
                    id=lesson["id"],
                    course_id=course["id"],
                    title=lesson["title"],
                )
                db.add(lesson_row)
            _apply_lesson(lesson_row, course["id"], lesson)
            if "chapters" in lesson:
                await mirror_chapters(db, lesson["id"], lesson["chapters"])
    if not catalog.get("partial"):
        await _retire_missing(db, catalog["courses"])
    await db.commit()
    return True


async def ensure_shared_catalog(db: AsyncSession) -> None:
    """Copy the shared catalog into this server when it is missing or has changed."""
    catalog = await asyncio.to_thread(load_shared_catalog)
    courses = catalog["courses"]
    if not courses and catalog.get("partial"):
        return
    if _CACHE.applied is catalog and (not courses or await db.get(TrainingCenterCourse, courses[0]["id"])):
        return
    async with _LOCK:
        if _CACHE.applied is catalog and (not courses or await db.get(TrainingCenterCourse, courses[0]["id"])):
            return
        try:
            if await _upsert(db, catalog):
                _CACHE.applied = catalog
        except IntegrityError:
            await db.rollback()
            logger.warning("[TrainingCenter] shared catalog raced another writer")


def catalog_for_edit() -> tuple[SharedCatalog, str | None]:
    """Distinguish an absent catalog from an unavailable or lossy snapshot."""
    meta = head_object(CATALOG_OBJECT_KEY) or {}
    etag = meta.get("ETag") or meta.get("Etag")
    try:
        raw = get_object_bytes(
            CATALOG_OBJECT_KEY, max_bytes=_MAX_BYTES + 1, log_prefix="[TrainingCenter]", raise_on_error=True
        )
    except OSError as exc:
        raise TrainingCenterError("catalog_unavailable") from exc
    if raw is None and not meta:
        return {"updated_at": "", "courses": []}, None
    if not raw or not etag:
        raise TrainingCenterError("catalog_unavailable")
    catalog = parse_shared_catalog(raw)
    if catalog.get("partial"):
        raise TrainingCenterError("catalog_unavailable")
    return catalog, etag


def edit_shared_course(
    course_id: str, edit: Callable[[SharedCourse], None], *, create: SharedCourse | None = None
) -> str:
    """Read the latest version, reject lossy rewrites and condition the PUT on its ETag."""
    try:
        catalog, etag = catalog_for_edit()
    except TrainingCenterError:
        return "failed"
    match = next((course for course in catalog["courses"] if course["id"] == course_id), None)
    if match is None:
        if create is None:
            return "local"
        match = create
        catalog["courses"].append(match)
    edit(match)
    catalog["updated_at"] = datetime.now(UTC).isoformat(timespec="microseconds")
    payload = json.dumps(catalog, ensure_ascii=False).encode("utf-8")
    if len(payload) > _MAX_BYTES or parse_shared_catalog(payload) != catalog:
        return "failed"
    if not upload_bytes(
        payload,
        CATALOG_OBJECT_KEY,
        content_type="application/json",
        log_prefix="[TrainingCenter]",
        if_match=etag,
        forbid_overwrite=etag is None,
    ):
        clear_shared_catalog_cache()
        return "failed"
    clear_shared_catalog_cache()
    return "updated"


def published_media(course: SharedCourse) -> frozenset[tuple[str, str, int]]:
    """Released cuts only; older catalogs omit the published status."""
    return frozenset(
        (row["id"], row["object_key"], row["duration_ms"])
        for row in course["lessons"]
        if row.get("status", STATUS_PUBLISHED) == STATUS_PUBLISHED
    )


def push_shared_course(course_id: str, *, cover_key: str) -> str:
    """A cover upload must never replace concurrent course metadata."""

    def edit(course: SharedCourse) -> None:
        course["cover_key"] = cover_key

    return edit_shared_course(course_id, edit)


def publish_outline(revision: str, lessons: list[OutlineLesson], *, initialize: bool = False) -> None:
    """Publish the ordered syllabus and mirror its fields on already released media."""
    rows = clean_outline(lessons)

    def edit(course: SharedCourse) -> None:
        current = course.get("outline")
        media = {item["id"]: item for item in course["lessons"]}
        if current is not None:
            # Compare the same effective durations used by lesson_fields, even on old outlines.
            for item in current:
                if item["id"] in media:
                    item["duration_ms"] = media[item["id"]]["duration_ms"]
            if initialize or outline_revision(current) != revision:
                clear_shared_catalog_cache()
                raise TrainingCenterError("outline_conflict")
        course["outline"] = rows
        for index, item in enumerate(rows):
            lesson = media.get(item["id"])
            if lesson is not None:
                if item["duration_ms"] != lesson["duration_ms"] or (
                    initialize and (item["title"], index) != (lesson["title"], lesson["sort_order"])
                ):
                    clear_shared_catalog_cache()
                    raise TrainingCenterError("outline_conflict")
                lesson.update(title=item["title"], sort_order=index)

    if edit_shared_course(COURSE_ID, edit) != "updated":
        raise TrainingCenterError("catalog_unavailable")


def publish_chapters(course_id: str, lesson_id: str, chapters: list[dict[str, Any]]) -> None:
    """An empty list explicitly clears existing markers on all servers."""

    def edit(course: SharedCourse) -> None:
        lesson = next((item for item in course["lessons"] if item["id"] == lesson_id), None)
        if lesson is None:
            raise TrainingCenterError("not_found")
        lesson["chapters"] = chapters

    if edit_shared_course(course_id, edit) != "updated":
        raise TrainingCenterError("catalog_unavailable")


def playback_kind(lesson: Any) -> str:
    """``file`` for a shared object, ``vod`` for a cloud-video row, else empty."""
    object_key = str(getattr(lesson, "object_key", "") or "").strip()
    if object_key_allowed(object_key, getattr(lesson, "course_id", None)):
        return "file"
    if getattr(lesson, "vod_media_id", None):
        return "vod"
    return ""
