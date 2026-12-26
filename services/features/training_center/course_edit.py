"""Optimistic course edits across the local mirror and shared MindSchool catalog."""

import asyncio
import hashlib
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.training_center import STATUS_PUBLISHED, TrainingCenterCourse, TrainingCenterLesson
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.shared_catalog import (
    SharedCourse,
    clear_shared_catalog_cache,
    edit_shared_course,
    is_shared_course,
    playback_kind,
    published_media,
)
from services.features.training_center.studio_upload import has_studio_jobs


class CourseMetadata(NamedTuple):
    """The fields replaced together by an author edit."""

    title: str
    summary: str
    status: str
    sort_order: int

    def revision(self, cover_key: str, media: Iterable[tuple[str, str, int]]) -> str:
        """Ignore timestamps, progress, outline order and unrelated courses."""
        payload = json.dumps([*self, cover_key, sorted(media)], separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(payload.encode()).hexdigest()


def course_revision(course: TrainingCenterCourse, lessons: Iterable[TrainingCenterLesson]) -> str:
    """Use actual released rows, never synthetic planned sections."""
    metadata = CourseMetadata(course.title, course.summary, course.status, course.sort_order)
    return metadata.revision(
        course.cover_key or "",
        (
            (row.id, row.object_key or row.vod_media_id or "", row.duration_ms)
            for row in lessons
            if row.status == STATUS_PUBLISHED
        ),
    )


def _push(course_id: str, metadata: CourseMetadata, expected: str) -> None:
    def edit(course: SharedCourse) -> None:
        current = CourseMetadata(
            course["title"], course["summary"], course.get("status", STATUS_PUBLISHED), course["sort_order"]
        )
        if current.revision(course["cover_key"], published_media(course)) != expected:
            clear_shared_catalog_cache()
            raise TrainingCenterError("conflict")
        course.update(
            title=metadata.title, summary=metadata.summary, status=metadata.status, sort_order=metadata.sort_order
        )

    # On a competing PUT, recheck this course and merge unrelated catalog edits once.
    for _ in range(2):
        result = edit_shared_course(course_id, edit)
        if result == "updated":
            return
        if result == "local":
            break
    raise TrainingCenterError("catalog_unavailable")


async def update_course(
    db: AsyncSession,
    course_id: str,
    metadata: CourseMetadata,
    *,
    edit_revision: str | None = None,
    require_playable: bool = True,
) -> str:
    """Check the author snapshot and return the revision written, before releasing the lock."""
    course = await db.get(TrainingCenterCourse, course_id, with_for_update=True, populate_existing=True)
    if course is None:
        raise TrainingCenterError("not_found")
    stmt = select(TrainingCenterLesson).filter_by(course_id=course_id, status=STATUS_PUBLISHED).with_for_update()
    lessons = (await db.scalars(stmt.execution_options(populate_existing=True))).all()
    current = course_revision(course, lessons)
    if edit_revision is not None and edit_revision != current:
        raise TrainingCenterError("conflict")
    if require_playable and metadata.status == STATUS_PUBLISHED and course.status != STATUS_PUBLISHED:
        if not any(row.duration_ms > 0 and playback_kind(row) for row in lessons):
            raise TrainingCenterError("not_ready")
    if await is_shared_course(db, course_id):
        await asyncio.to_thread(_push, course_id, metadata, current)
    elif metadata.status == STATUS_PUBLISHED and await has_studio_jobs(db, course_id):
        raise TrainingCenterError("not_ready")
    course.title, course.summary, course.status, course.sort_order = metadata
    course.updated_at = datetime.now(UTC)
    revision = course_revision(course, lessons)
    await db.commit()
    return revision
