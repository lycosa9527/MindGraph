"""Request constraints and domain rules for clip teaching."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from models.domain.auth import User
from services.features.clip_lessons.errors import ClipLessonError
from utils.auth.roles import is_school_admin, is_student

MAX_CHAPTERS = 40
MAX_CHAPTER_TITLE = 80
MAX_COMMENT_BODY = 2000
MAX_LESSON_TITLE = 200
MAX_INT = 2_147_483_647
Milliseconds = Annotated[int, Field(strict=True, ge=0, le=MAX_INT)]
Coordinate = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class SliceInput(BaseModel):
    """An occurrence; only new descendants of persisted splits have a split origin."""

    id: uuid.UUID
    title: str = Field(min_length=1, max_length=MAX_LESSON_TITLE)
    start_ms: Milliseconds
    end_ms: Milliseconds | None
    split_from: uuid.UUID | None = None


class SequenceBody(BaseModel):
    """Atomic title and ordered timeline edit."""

    title: str = Field(min_length=1, max_length=MAX_LESSON_TITLE)
    revision: int = Field(strict=True, ge=1, le=MAX_INT)
    slices: list[SliceInput] = Field(max_length=500)


class FrameMark(BaseModel):
    """Coordinates relative to the visible video frame, not its container."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["pin", "arrow", "box"]
    x: Coordinate
    y: Coordinate
    x2: Coordinate
    y2: Coordinate


class CommentBody(BaseModel):
    """General discussion, a timed root or a plain-text reply."""

    model_config = ConfigDict(extra="forbid")
    body: str = Field(default="", max_length=MAX_COMMENT_BODY)
    parent_id: int | None = Field(default=None, strict=True, ge=1, le=MAX_INT)
    slice_id: uuid.UUID | None = None
    source_version: int | None = Field(default=None, strict=True, ge=1, le=MAX_INT)
    start_ms: Milliseconds | None = None
    end_ms: Milliseconds | None = None
    tags: list[Tag] = Field(default_factory=list, max_length=32)
    marks: list[FrameMark] = Field(default_factory=list, max_length=100)

    def validate_content(self) -> None:
        """Only anchored roots can carry metadata or omit prose."""
        anchored = self.slice_id is not None and self.source_version is not None and self.start_ms is not None
        timed = any(value is not None for value in (self.slice_id, self.source_version, self.start_ms, self.end_ms))
        if timed and (not anchored or self.parent_id is not None):
            raise ClipLessonError("anchor_invalid")
        if not anchored and (self.tags or self.marks):
            raise ClipLessonError("anchor_invalid")
        if not (self.tags or self.marks or self.body.strip()):
            raise ClipLessonError("comment_invalid")


def contains_time(start: int, end: int | None, point: int, until: int | None) -> bool:
    """Test an observation against a half-open slice. Ranges may end at its boundary."""
    if point < start or (end is not None and point >= end):
        return False
    return until is None or (point < until and (end is None or until <= end))


@dataclass(frozen=True)
class ChapterDraft:
    """One legacy chapter start."""

    title: str
    start_ms: int


def parse_lesson_id(value: str) -> str:
    """Return a canonical lesson id, or reject a value that is not a UUID."""
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise ClipLessonError("not_found", 404) from exc


def validate_trim(start_ms: int, end_ms: int | None) -> tuple[int, int | None]:
    """Accept a playback window. ``end_ms`` None means through the end of the file."""
    if start_ms < 0 or (end_ms is not None and end_ms <= start_ms):
        raise ClipLessonError("trim_invalid", 400)
    return start_ms, end_ms


def chapter_in_window(start_ms: int, trim_start: int, trim_end: int | None) -> bool:
    """True when the chapter start sits inside the saved trim."""
    if start_ms < trim_start:
        return False
    if trim_end is not None and start_ms >= trim_end:
        return False
    return True


def normalize_chapters(
    drafts: list[ChapterDraft],
    trim_start: int,
    trim_end: int | None,
) -> list[ChapterDraft]:
    """Validate and order chapter starts. Reject duplicates and points outside the trim."""
    if len(drafts) > MAX_CHAPTERS:
        raise ClipLessonError("chapter_invalid", 400)
    seen: set[int] = set()
    cleaned: list[ChapterDraft] = []
    for draft in drafts:
        title = draft.title.strip()
        if not title or len(title) > MAX_CHAPTER_TITLE or draft.start_ms < 0:
            raise ClipLessonError("chapter_invalid", 400)
        if draft.start_ms in seen or not chapter_in_window(draft.start_ms, trim_start, trim_end):
            raise ClipLessonError("chapter_invalid", 400)
        seen.add(draft.start_ms)
        cleaned.append(ChapterDraft(title=title, start_ms=draft.start_ms))
    cleaned.sort(key=lambda row: row.start_ms)
    return cleaned


def drop_chapters_outside(
    drafts: list[ChapterDraft],
    trim_start: int,
    trim_end: int | None,
) -> list[ChapterDraft]:
    """Keep chapters that still sit inside a newly saved trim."""
    kept = [row for row in drafts if chapter_in_window(row.start_ms, trim_start, trim_end)]
    kept.sort(key=lambda row: row.start_ms)
    return kept


def normalize_title(value: str) -> str:
    """Trim a lesson title down to the column width."""
    title = value.strip()
    if not title or len(title) > MAX_LESSON_TITLE:
        raise ClipLessonError("title_invalid", 400)
    return title


def assert_reply_target(
    *,
    parent_lesson_id: str,
    lesson_id: str,
    parent_parent_id: int | None,
    parent_deleted: bool,
) -> None:
    """Allow a reply only to a live root comment on the same lesson."""
    if parent_deleted or parent_lesson_id != lesson_id:
        raise ClipLessonError("parent_not_found", 404)
    if parent_parent_id is not None:
        raise ClipLessonError("reply_depth", 400)


def require_organization_id(user: User) -> int:
    """Only non-student members may enter the organization research room."""
    if is_student(user):
        raise ClipLessonError("forbidden", 403)
    if user.organization_id is None:
        raise ClipLessonError("organization_required", 403)
    return int(user.organization_id)


def require_manager(user: User) -> int:
    """Check management before processing potentially large uploads."""
    organization_id = require_organization_id(user)
    if not is_school_admin(user):
        raise ClipLessonError("forbidden", 403)
    return organization_id


def can_delete_comment(user: User, author_id: int) -> bool:
    """In a visible lesson, authors and school admins may moderate."""
    return int(user.id) == author_id or is_school_admin(user)
