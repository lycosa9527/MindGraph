"""Persist ordered occurrences and carry contained observations across explicit splits."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.clip_lesson import ClipLesson, ClipLessonComment, ClipLessonSlice
from services.features.clip_lessons.errors import ClipLessonError
from services.features.clip_lessons.rules import ChapterDraft, SliceInput, contains_time, normalize_title


async def load_slices(db: AsyncSession, lesson_id: str) -> list[ClipLessonSlice]:
    """Playback order is entirely independent of source start time."""
    rows = await db.scalars(
        select(ClipLessonSlice).where(ClipLessonSlice.lesson_id == lesson_id).order_by(ClipLessonSlice.position)
    )
    return list(rows)


def _validate(
    previous: dict[str, ClipLessonSlice], drafts: list[SliceInput], duration: int | None
) -> dict[str, list[SliceInput]]:
    seen: set[str] = set()
    splits: dict[str, list[SliceInput]] = {}
    for draft in drafts:
        sid = str(draft.id)
        end = draft.end_ms
        if sid in seen or (end is not None and end <= draft.start_ms):
            raise ClipLessonError("slice_invalid")
        if duration and (draft.start_ms >= duration or (end is not None and end > duration)):
            raise ClipLessonError("slice_invalid")
        seen.add(sid)
        if draft.split_from is not None:
            origin = str(draft.split_from)
            if sid in previous or origin not in previous:
                raise ClipLessonError("split_invalid")
            splits.setdefault(origin, []).append(draft)
    return splits


async def _transfer_notes(
    db: AsyncSession,
    lesson: ClipLesson,
    previous: dict[str, ClipLessonSlice],
    drafts: list[SliceInput],
    splits: dict[str, list[SliceInput]],
) -> None:
    retained = {str(draft.id): draft for draft in drafts}
    notes = await db.scalars(
        select(ClipLessonComment).where(
            ClipLessonComment.lesson_id == lesson.id,
            ClipLessonComment.source_version == lesson.source_version,
            ClipLessonComment.slice_id.in_(splits.keys()),
            ClipLessonComment.parent_id.is_(None),
            ClipLessonComment.is_deleted.is_(False),
        )
    )
    for note in notes:
        origin = note.slice_id
        start, end = note.start_ms, note.end_ms
        if origin is None or start is None:
            continue
        before = previous[origin]
        if not contains_time(before.start_ms, before.end_ms, start, end):
            continue
        left = retained.get(origin)
        if left and contains_time(left.start_ms, left.end_ms, start, end):
            continue
        matches = [part for part in splits[origin] if contains_time(part.start_ms, part.end_ms, start, end)]
        if len(matches) == 1:
            note.slice_id = str(matches[0].id)


async def write_sequence(
    db: AsyncSession,
    lesson: ClipLesson,
    drafts: list[SliceInput],
    duration: int | None = None,
) -> None:
    """Replace a locked lesson's timeline without a transient position collision."""
    previous = {row.id: row for row in await load_slices(db, lesson.id)}
    splits = _validate(previous, drafts, duration)
    if splits:
        await _transfer_notes(db, lesson, previous, drafts, splits)
    rows = [
        ClipLessonSlice(
            id=str(draft.id),
            lesson_id=lesson.id,
            position=position,
            title=normalize_title(draft.title),
            start_ms=draft.start_ms,
            end_ms=draft.end_ms,
        )
        for position, draft in enumerate(drafts)
    ]
    if [(s.id, s.start_ms, s.end_ms) for s in previous.values()] != [(s.id, s.start_ms, s.end_ms) for s in rows]:
        lesson.finished_revision = None
    await db.execute(delete(ClipLessonSlice).where(ClipLessonSlice.lesson_id == lesson.id))
    db.add_all(rows)
    try:
        await db.flush()
    except IntegrityError as exc:
        # A UUID belonging to another lesson must never be adopted or overwritten.
        raise ClipLessonError("slice_invalid") from exc


def legacy_sequence(
    lesson: ClipLesson,
    chapters: list[ChapterDraft],
    current: list[ClipLessonSlice],
) -> list[SliceInput]:
    """Give a legacy contiguous timeline stable ids wherever its boundaries survive."""
    if not (lesson.local_video_key or lesson.vod_media_id):
        return []
    by_start = {item.start_ms: item for item in current}
    first = by_start.get(lesson.trim_start_ms)
    titles = {lesson.trim_start_ms: first.title if first else lesson.title}
    titles.update((chapter.start_ms, chapter.title) for chapter in chapters)
    starts = sorted(titles)
    drafts: list[SliceInput] = []
    for index, start in enumerate(starts):
        existing = by_start.get(start)
        origin = next((s for s in current if contains_time(s.start_ms, s.end_ms, start, None)), None)
        drafts.append(
            SliceInput(
                id=UUID(existing.id) if existing else uuid4(),
                title=titles[start],
                start_ms=start,
                end_ms=starts[index + 1] if index + 1 < len(starts) else lesson.trim_end_ms,
                split_from=UUID(origin.id) if origin and not existing else None,
            )
        )
    return drafts


async def require_legacy_timeline(
    db: AsyncSession, lesson: ClipLesson, chapters: list[ChapterDraft]
) -> list[ClipLessonSlice]:
    """An old trim/chapters client cannot silently flatten an edited sequence."""
    current = await load_slices(db, lesson.id)
    expected = legacy_sequence(lesson, chapters, current)
    if [(s.start_ms, s.end_ms, s.title) for s in current] != [(s.start_ms, s.end_ms, s.title) for s in expected]:
        raise ClipLessonError("sequence_required", 409)
    return current
