"""Private, recording-bound cut lists. Drafts never enter the published sequence."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from services.features.clip_lessons.errors import ClipLessonError
from services.features.clip_lessons.lessons import check_source, get_visible_lesson, video_meta
from services.features.clip_lessons.rules import MAX_INT, SliceInput
from services.utils import tencent_cos_client as cos
from services.utils.error_types import BACKGROUND_INFRA_ERRORS

_MAX_BYTES = 1024 * 1024


class DraftBody(BaseModel):
    """Only the source version and cut list come from the browser."""

    model_config = ConfigDict(extra="forbid")
    source_version: int = Field(strict=True, ge=0, le=MAX_INT)
    slices: list[SliceInput] = Field(min_length=1, max_length=500)

    def validate_ranges(self, duration_ms: int | None) -> None:
        """Repeated footage is legal; duplicate occurrence IDs and empty ranges are not."""
        seen: set[UUID] = set()
        limit = duration_ms or MAX_INT
        for item in self.slices:
            if item.id in seen or not item.title.strip() or item.start_ms >= limit:
                raise ClipLessonError("slice_invalid")
            if item.end_ms is not None and not item.start_ms < item.end_ms <= limit:
                raise ClipLessonError("slice_invalid")
            seen.add(item.id)


@dataclass(frozen=True)
class DraftTarget:
    """Immutable access snapshot safe to use after releasing the lesson lock."""

    key: str
    source_version: int
    duration_ms: int | None


async def draft_target(db: AsyncSession, user: User, lesson_id: str, source_version: int) -> DraftTarget:
    """Resolve the key from the authenticated actor and the RLS-visible lesson only."""
    lesson = await get_visible_lesson(db, user, lesson_id)
    check_source(lesson, source_version)
    if not (lesson.local_video_key or lesson.vod_media_id):
        raise ClipLessonError("video_missing", 409)
    _, duration = await video_meta(db, lesson)
    key = cos.cos_object_key(f"clip-teaching/outputs/{lesson.organization_id}/{lesson.id}/drafts/{user.id}.json")
    return DraftTarget(key, lesson.source_version, duration)


def read_draft(target: DraftTarget) -> dict:
    """Treat a missing or superseded recording's draft as empty, not a COS failure."""
    empty = {"source_version": target.source_version, "slices": []}
    try:
        raw = cos.get_object_bytes(target.key, max_bytes=_MAX_BYTES + 1, raise_on_error=True)
    except BACKGROUND_INFRA_ERRORS as exc:
        raise ClipLessonError("draft_unavailable", 503) from exc
    if raw is None:
        return empty
    if len(raw) > _MAX_BYTES:
        raise ClipLessonError("draft_invalid", 502)
    try:
        body = DraftBody.model_validate_json(raw)
        if body.source_version != target.source_version:
            return empty
        body.validate_ranges(target.duration_ms)
    except (ValidationError, ClipLessonError) as exc:
        raise ClipLessonError("draft_invalid", 502) from exc
    return body.model_dump(mode="json", exclude_defaults=True)


def save_draft(target: DraftTarget, body: DraftBody) -> dict:
    """Persist the private JSON object without publishing or starting analysis."""
    if body.source_version != target.source_version:
        raise ClipLessonError("source_changed", 409)
    body.validate_ranges(target.duration_ms)
    raw = body.model_dump_json(exclude_defaults=True).encode("utf-8")
    try:
        uploaded = cos.upload_bytes(raw, target.key, content_type="application/json", acl="private")
    except BACKGROUND_INFRA_ERRORS as exc:
        raise ClipLessonError("draft_unavailable", 503) from exc
    if not uploaded:
        raise ClipLessonError("draft_unavailable", 503)
    return body.model_dump(mode="json", exclude_defaults=True)
