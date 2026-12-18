"""Organization comment threads on a clip lesson."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.clip_lesson import ClipLesson, ClipLessonComment, ClipLessonSlice
from services.features.clip_lessons.errors import ClipLessonError
from services.features.clip_lessons.lessons import commit_shared, get_visible_lesson, video_meta
from services.features.clip_lessons.rules import CommentBody, assert_reply_target, can_delete_comment, contains_time
from services.features.clip_lessons.serialize import comment_payload


async def list_comments(db: AsyncSession, user: User, lesson_id: str) -> list[dict[str, object]]:
    """Root comments newest first, each with replies oldest first."""
    lesson = await get_visible_lesson(db, user, lesson_id)
    result = await db.execute(
        select(ClipLessonComment, User.name)
        .outerjoin(User, User.id == ClipLessonComment.user_id)
        .where(ClipLessonComment.lesson_id == lesson.id, ClipLessonComment.is_deleted.is_(False))
        .order_by(ClipLessonComment.created_at.asc(), ClipLessonComment.id.asc())
        .execution_options(populate_existing=True)
    )
    names: dict[int, str] = {}
    replies: dict[int, list[ClipLessonComment]] = {}
    roots: list[ClipLessonComment] = []
    for row, name in result:
        names[row.user_id] = (name or "").strip()
        if row.parent_id is None:
            roots.append(row)
            continue
        replies.setdefault(int(row.parent_id), []).append(row)
    roots.reverse()
    payload: list[dict[str, object]] = []
    for root in roots:
        nested = [
            comment_payload(
                reply,
                author_name=names.get(int(reply.user_id), ""),
                replies=[],
                can_delete=can_delete_comment(user, int(reply.user_id)),
            )
            for reply in replies.get(int(root.id), [])
        ]
        payload.append(
            comment_payload(
                root,
                author_name=names.get(int(root.user_id), ""),
                replies=nested,
                can_delete=can_delete_comment(user, int(root.user_id)),
            )
        )
    return payload


async def _validate_anchor(db: AsyncSession, lesson: ClipLesson, draft: CommentBody) -> None:
    if draft.slice_id is None:
        return
    if draft.source_version != lesson.source_version or not (lesson.vod_media_id or lesson.local_video_key):
        raise ClipLessonError("source_changed", 409)
    if lesson.finished_revision is None:
        raise ClipLessonError("editing_not_finished", 409)
    item = await db.scalar(
        select(ClipLessonSlice).where(ClipLessonSlice.lesson_id == lesson.id, ClipLessonSlice.id == str(draft.slice_id))
    )
    if item is None or draft.start_ms is None:
        raise ClipLessonError("anchor_invalid")
    _, duration = await video_meta(db, lesson)
    end = item.end_ms
    if duration:
        end = min(end, duration) if end is not None else duration
    if not contains_time(item.start_ms, end, draft.start_ms, draft.end_ms):
        raise ClipLessonError("anchor_invalid")


async def add_comment(db: AsyncSession, user: User, lesson_id: str, draft: CommentBody) -> list[dict[str, object]]:
    """Post a root comment or a single-level reply."""
    lesson = await get_visible_lesson(db, user, lesson_id, writing=True)
    draft.validate_content()
    await _validate_anchor(db, lesson, draft)
    if draft.parent_id is not None:
        parent = await db.get(ClipLessonComment, draft.parent_id)
        if parent is None:
            raise ClipLessonError("parent_not_found", 404)
        assert_reply_target(
            parent_lesson_id=parent.lesson_id,
            lesson_id=lesson.id,
            parent_parent_id=parent.parent_id,
            parent_deleted=bool(parent.is_deleted),
        )
    row = ClipLessonComment(
        lesson_id=lesson.id,
        user_id=int(user.id),
        parent_id=draft.parent_id,
        body=draft.body.strip(),
        slice_id=str(draft.slice_id) if draft.slice_id is not None else None,
        source_version=draft.source_version,
        start_ms=draft.start_ms,
        end_ms=draft.end_ms,
        tags=list(dict.fromkeys(draft.tags)),
        marks=[mark.model_dump() for mark in draft.marks],
        is_deleted=False,
        created_at=datetime.now(UTC),
    )
    db.add(row)
    await commit_shared(db, user, lesson.id)
    return await list_comments(db, user, lesson_id)


async def delete_comment(db: AsyncSession, user: User, lesson_id: str, comment_id: int) -> list[dict[str, object]]:
    """Soft-delete a comment the author or a school administrator may remove."""
    lesson = await get_visible_lesson(db, user, lesson_id, writing=True)
    row = await db.get(ClipLessonComment, comment_id)
    if row is None or row.lesson_id != lesson.id or row.is_deleted:
        raise ClipLessonError("not_found", 404)
    if not can_delete_comment(user, int(row.user_id)):
        raise ClipLessonError("forbidden", 403)
    row.is_deleted = True
    await commit_shared(db, user, lesson.id)
    return await list_comments(db, user, lesson_id)
