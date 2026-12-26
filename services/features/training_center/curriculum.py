"""Editable sections for courses whose lessons are defined by the shared COS catalog."""

import asyncio
import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.training_center import STATUS_DRAFT, TrainingCenterCourse, TrainingCenterLesson
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.shared_catalog import (
    SharedCourse,
    SharedLesson,
    clear_shared_catalog_cache,
    edit_shared_course,
    mirror_curriculum,
    object_key_allowed,
)
from services.features.training_center.zgq_outline import COURSE_ID, OutlineLesson, clean_outline_rows, lesson_fields


def current_lessons(
    course: TrainingCenterCourse, lessons: Sequence[TrainingCenterLesson]
) -> list[TrainingCenterLesson]:
    """Exclude retired mirrors, not staged CLI drafts or newly released studio media."""
    if course.id == COURSE_ID or not any(row.object_key for row in lessons):
        return list(lessons)
    members = {patch["id"] for patch in course.outline_overrides or []}
    current = [
        row
        for row in lessons
        if course.outline_overrides is None or not row.object_key or row.status != STATUS_DRAFT or row.id in members
    ]
    # A legacy CLI import can have tied sort orders. Match COS independently of SQL collation.
    return sorted(current, key=lambda row: (row.sort_order, row.title, row.id))


def _revision(lessons: Iterable[Mapping[str, Any]]) -> str:
    values = [
        (row["sort_order"], row["title"], row["id"], row["duration_ms"], row.get("lecture_title"), row["object_key"])
        for row in lessons
    ]
    return hashlib.sha256(json.dumps(sorted(values)).encode()).hexdigest()


def curriculum_revision(course: TrainingCenterCourse, lessons: list[TrainingCenterLesson]) -> str | None:
    """Only a nonempty course made exclusively of its own shared files is editable."""
    if course.id == COURSE_ID or not lessons:
        return None
    if any(row.vod_media_id or not object_key_allowed(row.object_key or "", course.id) for row in lessons):
        return None
    return _revision({**lesson_fields(course, row), "object_key": row.object_key} for row in lessons)


def _publish(course_id: str, revision: str, lessons: list[OutlineLesson]) -> list[SharedLesson]:
    rows = clean_outline_rows(lessons)
    updated: list[SharedLesson] = []

    def edit(course: SharedCourse) -> None:
        if _revision(course["lessons"]) != revision:
            clear_shared_catalog_cache()
            raise TrainingCenterError("outline_conflict")
        updated.clear()
        media = {row["id"]: row for row in course["lessons"]}
        for index, row in enumerate(rows):
            lesson = media[row["id"]]
            lesson.update(title=row["title"], lecture_title=row["lecture_title"], sort_order=index)
            updated.append(lesson)
        course["lessons"] = updated

    # Recheck the winner of a competing PUT once; only unrelated edits can be merged.
    for _ in range(2):
        result = edit_shared_course(course_id, edit)
        if result == "updated":
            return updated
        if result == "local":
            clear_shared_catalog_cache()
            raise TrainingCenterError("outline_conflict")
    raise TrainingCenterError("catalog_unavailable")


async def save_curriculum(
    db: AsyncSession,
    course: TrainingCenterCourse,
    catalog: Sequence[TrainingCenterLesson],
    revision: str,
    lessons: list[OutlineLesson],
) -> str:
    """Validate under the course lock and change the mirror only after a conditional COS write."""
    current = current_lessons(course, catalog)
    expected = curriculum_revision(course, current)
    if not expected:
        raise TrainingCenterError("not_found")
    if revision != expected:
        raise TrainingCenterError("outline_conflict")
    media = {row.id: row for row in current}
    if len(lessons) != len(media) or {item.id for item in lessons} != media.keys():
        raise TrainingCenterError("bad_outline")
    if any(item.duration_ms != media[item.id].duration_ms for item in lessons):
        raise TrainingCenterError("bad_outline")
    updated = await asyncio.to_thread(_publish, course.id, revision, lessons)
    for row in updated:
        lesson = media[row["id"]]
        lesson.title, lesson.sort_order = row["title"], row["sort_order"]
    await mirror_curriculum(db, course, updated)
    return _revision(updated)
