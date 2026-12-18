"""Private COS mirror of the current shared cut and its visible discussion."""

from __future__ import annotations

import asyncio
import json
import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.clip_lesson import ClipLesson, ClipLessonChapter, ClipLessonComment, ClipLessonSlice
from services.features.clip_lessons import storage
from services.features.clip_lessons.serialize import chapter_payload, iso
from services.utils import tencent_cos_client as cos
from services.utils.error_types import BACKGROUND_INFRA_ERRORS

logger = logging.getLogger(__name__)
_COS_ERRORS = (
    *BACKGROUND_INFRA_ERRORS,
    KeyError,
    *(error for error in (cos.CosClientError, cos.CosServiceError) if error is not None),
)


def _prefix(org_id: int, lesson_id: str) -> str:
    return cos.cos_object_key(f"clip-teaching/outputs/{int(org_id)}/{UUID(lesson_id)}/")


async def _comments(db: AsyncSession, lesson_id: str) -> list[dict[str, object]]:
    """Keep live threads only: soft-deleting a root hides every reply too."""
    rows = await db.scalars(
        select(ClipLessonComment)
        .where(ClipLessonComment.lesson_id == lesson_id, ClipLessonComment.is_deleted.is_(False))
        .order_by(ClipLessonComment.created_at, ClipLessonComment.id)
        .execution_options(populate_existing=True)
    )
    roots: list[dict[str, object]] = []
    replies: dict[int, list[dict[str, object]]] = {}
    for row in rows:
        item: dict[str, object] = {
            "id": row.id,
            "user_id": row.user_id,
            "created_at": iso(row.created_at),
            "body": row.body,
            "slice_id": row.slice_id,
            "source_version": row.source_version,
            "start_ms": row.start_ms,
            "end_ms": row.end_ms,
            "tags": row.tags or [],
            "marks": row.marks or [],
        }
        if row.parent_id is None:
            item["replies"] = replies.setdefault(row.id, [])
            roots.append(item)
        else:
            replies.setdefault(row.parent_id, []).append(item)
    roots.reverse()
    return roots


def _upload(key: str, payload: dict[str, object]) -> None:
    try:
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        if not cos.upload_bytes(data, key, acl="private", content_type="application/json", max_retries=1):
            logger.warning("[ClipLesson] Shared snapshot upload failed key=%s", key)
    except _COS_ERRORS as exc:
        logger.warning("[ClipLesson] Shared snapshot upload failed key=%s: %s", key, type(exc).__name__)


async def publish_shared(db: AsyncSession, lesson: ClipLesson) -> None:
    """Mirror one consistent cut, including any anchors transferred by a split.

    The caller holds the shared lesson lock in a fresh actor transaction. Refresh
    the identity map too: a later edit may have committed before we got the lock.
    """
    slices = await db.scalars(
        select(ClipLessonSlice)
        .where(ClipLessonSlice.lesson_id == lesson.id)
        .order_by(ClipLessonSlice.position)
        .execution_options(populate_existing=True)
    )
    chapters = await db.scalars(
        select(ClipLessonChapter)
        .where(ClipLessonChapter.lesson_id == lesson.id)
        .order_by(ClipLessonChapter.start_ms)
        .execution_options(populate_existing=True)
    )
    payload: dict[str, object] = {
        "schema_version": 1,
        "organization_id": lesson.organization_id,
        "lesson_id": lesson.id,
        "revision": lesson.revision,
        "source_version": lesson.source_version,
        "title": lesson.title,
        "trim_start_ms": lesson.trim_start_ms,
        "trim_end_ms": lesson.trim_end_ms,
        "slices": [
            {"id": item.id, "title": item.title, "start_ms": item.start_ms, "end_ms": item.end_ms} for item in slices
        ],
        "chapters": [chapter_payload(item) for item in chapters],
        "comments": await _comments(db, lesson.id),
    }
    key = _prefix(lesson.organization_id, lesson.id) + "shared.json"
    # Cancelling a to_thread await does not stop the PUT. Keep the lock until
    # the thread finishes so it cannot overwrite a newer edit or undo cleanup.
    upload = asyncio.create_task(asyncio.to_thread(_upload, key, payload))
    try:
        await asyncio.shield(upload)
    except asyncio.CancelledError:
        await upload
        raise


def _delete_outputs(prefix: str) -> None:
    for item in cos.list_prefix(prefix):
        key = item.get("key")
        # list_prefix strips the trailing slash before listing. Recheck it here.
        if not isinstance(key, str) or not key.startswith(prefix) or {"..", "."}.intersection(key.split("/")):
            continue
        try:
            if not cos.delete_object(key):
                logger.warning("[ClipLesson] Output deletion failed key=%s", key)
        except _COS_ERRORS as exc:
            logger.warning("[ClipLesson] Output deletion failed key=%s: %s", key, type(exc).__name__)


async def delete_outputs(org_id: int, lesson_id: str) -> None:
    """Remove all private outputs, never shared catalog videos or other lessons."""
    if storage.uses_local_disk():
        return
    try:
        await asyncio.to_thread(_delete_outputs, _prefix(org_id, lesson_id))
    except _COS_ERRORS as exc:
        logger.warning("[ClipLesson] Output cleanup failed lesson=%s: %s", lesson_id, type(exc).__name__)
