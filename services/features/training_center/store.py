"""Courses, the watch clock, and the certificate gate."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.certification import CertCertificate
from models.domain.training_center import (
    DEFAULT_CERTIFICATE_ISSUER,
    DEFAULT_CERTIFICATE_TITLE,
    DEFAULT_SERIAL_PREFIX,
    SETTINGS_ID,
    STATUS_PUBLISHED,
    TrainingCenterActivity,
    TrainingCenterChapter,
    TrainingCenterCourse,
    TrainingCenterLesson,
    TrainingCenterSettings,
    TrainingCenterWatch,
)
from models.domain.vod import VodMedia
from services.features.certification.bank_seed import SEED_EXAM_ID
from services.features.training_center.course_cover import MAX_COVER_BYTES, cover_object_key, cover_type, prepare_cover
from services.features.training_center.course_edit import CourseMetadata, course_revision, update_course
from services.features.training_center.coverage import LessonRequirement
from services.features.training_center.credit import STALE_MS, WatchClock, apply_beat
from services.features.training_center.curriculum import current_lessons, curriculum_revision, save_curriculum
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.hls_access import (
    hls_prefix,
    load_hls_playlist,
    open_hls_segment,
    playback_playlist,
    read_hls_key,
    segment_allowed,
    segment_name_ok,
)
from services.features.training_center.pdf import build_certificate_pdf
from services.features.training_center.shared_catalog import (
    cover_key_allowed,
    ensure_shared_catalog,
    is_shared_course,
    mirror_chapters,
    object_key_allowed,
    playback_kind,
    publish_chapters,
    publish_outline,
    push_shared_course,
)
from services.features.training_center.studio_upload import has_studio_jobs
from services.features.training_center.zgq_outline import (
    COURSE_ID,
    OutlineLesson,
    apply_outline,
    lesson_fields,
    outline_revision,
    with_planned_sections,
)
from services.features.vod.catalog import issue_play_token
from services.features.vod.credentials import TencentVodNotConfiguredError
from services.utils.tencent_cos_client import get_object_bytes, upload_bytes
from utils.db.session_open import release_open_transaction

_BEIJING = timezone(timedelta(hours=8))


def _now() -> datetime:
    return datetime.now(UTC)


async def ensure_settings(db: AsyncSession) -> TrainingCenterSettings:
    """The certificate wording. Inserted once."""
    row = await db.get(TrainingCenterSettings, SETTINGS_ID)
    if row is not None:
        return row
    row = TrainingCenterSettings(
        id=SETTINGS_ID,
        certificate_title=DEFAULT_CERTIFICATE_TITLE,
        issuer_name=DEFAULT_CERTIFICATE_ISSUER,
    )
    db.add(row)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await db.get(TrainingCenterSettings, SETTINGS_ID)
        if existing is None:
            raise
        return existing
    await db.refresh(row)
    return row


def _chapter_payload(row: TrainingCenterChapter) -> dict[str, Any]:
    return {"id": row.id, "title": row.title, "start_ms": row.start_ms}


def _utc_iso(value: datetime) -> str:
    aware = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return aware.astimezone(UTC).isoformat()


def _lesson_payload(
    course: TrainingCenterCourse,
    lesson: TrainingCenterLesson,
    chapters: list[TrainingCenterChapter],
    watch: TrainingCenterWatch | None,
    watch_percent: int,
    *,
    include_media: bool,
) -> dict[str, Any]:
    fields = lesson_fields(course, lesson)
    body: dict[str, Any] = {
        **fields,
        "status": lesson.status,
        **LessonRequirement.from_fields(fields, watch_percent).payload(watch),
        "has_video": playback_kind(lesson) != "",
        "playback": playback_kind(lesson),
        "chapters": [_chapter_payload(item) for item in chapters],
    }
    if include_media:
        body["vod_media_id"] = lesson.vod_media_id or ""
    return body


async def _load_tree(
    db: AsyncSession,
) -> tuple[
    list[TrainingCenterCourse],
    dict[str, list[TrainingCenterLesson]],
    dict[str, list[TrainingCenterChapter]],
]:
    course_stmt = select(TrainingCenterCourse).order_by(TrainingCenterCourse.sort_order, TrainingCenterCourse.title)
    lesson_stmt = select(TrainingCenterLesson).order_by(TrainingCenterLesson.sort_order, TrainingCenterLesson.title)
    chapter_stmt = select(TrainingCenterChapter).order_by(
        TrainingCenterChapter.start_ms, TrainingCenterChapter.sort_order
    )
    courses = list((await db.execute(course_stmt)).scalars().all())
    lessons = list((await db.execute(lesson_stmt)).scalars().all())
    chapters = list((await db.execute(chapter_stmt)).scalars().all())
    by_course: dict[str, list[TrainingCenterLesson]] = {}
    for lesson in lessons:
        by_course.setdefault(lesson.course_id, []).append(lesson)
    by_lesson: dict[str, list[TrainingCenterChapter]] = {}
    for chapter in chapters:
        by_lesson.setdefault(chapter.lesson_id, []).append(chapter)
    return courses, by_course, by_lesson


async def _watches(db: AsyncSession, user_id: int) -> dict[str, TrainingCenterWatch]:
    rows = (await db.execute(select(TrainingCenterWatch).where(TrainingCenterWatch.user_id == user_id))).scalars().all()
    return {row.lesson_id: row for row in rows}


async def list_program(db: AsyncSession, user_id: int, *, author: bool) -> dict[str, Any]:
    """Courses the teacher can open, plus the author form when this account may edit them."""
    await ensure_shared_catalog(db)
    settings = await ensure_settings(db)
    courses, by_course, by_lesson = await _load_tree(db)
    watches = await _watches(db, user_id)
    items: list[dict[str, Any]] = []
    for course in courses:
        if not author and course.status != "published":
            continue
        current = current_lessons(course, by_course.get(course.id, []))
        lesson_rows = []
        for lesson in current:
            if not author and lesson.status != "published":
                continue
            lesson_rows.append(
                _lesson_payload(
                    course,
                    lesson,
                    by_lesson.get(lesson.id, []),
                    watches.get(lesson.id),
                    settings.watch_percent,
                    include_media=author,
                )
            )
        lessons = with_planned_sections(course, lesson_rows)
        item = {
            "id": course.id,
            "title": course.title,
            "summary": course.summary,
            "cover_url": _cover_url(course),
            "status": course.status,
            "sort_order": course.sort_order,
            "lessons": lessons,
        }
        if author:
            item["edit_revision"] = course_revision(course, by_course.get(course.id, []))
        if author and course.id == COURSE_ID:
            item["outline_revision"] = outline_revision(lessons)
        elif author and (revision := curriculum_revision(course, current)):
            item["curriculum_revision"] = revision
        items.append(item)
    return {"author": author, "watch_percent": settings.watch_percent, "courses": items}


async def list_history(db: AsyncSession, user_id: int, *, author: bool, limit: int = 5) -> dict[str, Any]:
    """Recent milestones for this teacher, filtered by current visibility before limiting."""
    await ensure_shared_catalog(db)
    stmt = (
        select(TrainingCenterActivity, TrainingCenterLesson, TrainingCenterCourse)
        .join(TrainingCenterLesson, TrainingCenterActivity.lesson_id == TrainingCenterLesson.id)
        .join(TrainingCenterCourse, TrainingCenterLesson.course_id == TrainingCenterCourse.id)
        .where(TrainingCenterActivity.user_id == user_id)
        .order_by(TrainingCenterActivity.occurred_at.desc(), TrainingCenterActivity.id.desc())
    )
    if not author:
        stmt = stmt.where(TrainingCenterCourse.status == "published", TrainingCenterLesson.status == "published")
    rows = await db.execute(stmt.limit(limit))
    items = []
    for event, lesson, course in rows:
        fields = lesson_fields(course, lesson)
        items.append(
            {
                "lesson_id": event.lesson_id,
                "lesson_title": fields["title"],
                **({"duration_ms": fields["duration_ms"]} if "lecture_title" in fields else {}),
                "course_id": course.id,
                "course_title": course.title,
                "kind": event.kind,
                "occurred_at": _utc_iso(event.occurred_at),
                "position_ms": event.position_ms,
                "credited_ms": event.credited_ms,
            }
        )
    return {"items": items}


def _cover_url(course: TrainingCenterCourse) -> str:
    if not cover_key_allowed(course.cover_key or "", course.id):
        return ""
    version = hashlib.sha256((course.cover_key or "").encode()).hexdigest()[:12]
    return f"/api/certification/center/courses/{course.id}/cover?v={version}"


async def _course(db: AsyncSession, course_id: str, *, lock: bool = False) -> TrainingCenterCourse:
    row = await db.get(TrainingCenterCourse, course_id, with_for_update=lock, populate_existing=lock)
    if row is None:
        raise TrainingCenterError("not_found")
    return row


async def _lesson(db: AsyncSession, lesson_id: str) -> TrainingCenterLesson:
    row = await db.get(TrainingCenterLesson, lesson_id)
    if row is None:
        raise TrainingCenterError("not_found")
    return row


async def _resolve_media(db: AsyncSession, raw: str) -> VodMedia:
    """Catalog id or the Tencent FileId shown in 云点播."""
    row = await db.get(VodMedia, raw)
    if row is not None:
        return row
    stmt = select(VodMedia).where(VodMedia.file_id == raw)
    found = (await db.execute(stmt)).scalars().first()
    if found is None:
        raise TrainingCenterError("not_found")
    return found


async def _duration_from_media(db: AsyncSession, media_id: str, duration_ms: int) -> tuple[str, int]:
    media = await _resolve_media(db, media_id)
    if duration_ms > 0:
        return media.id, duration_ms
    return media.id, int(media.duration_ms or 0)


async def save_course(
    db: AsyncSession,
    *,
    title: str,
    summary: str,
    status: str,
    sort_order: int,
    course_id: str | None,
) -> str:
    """Store a course shell; internal imports may seed courses before their lessons."""
    if course_id:
        metadata = CourseMetadata(title, summary, status, sort_order)
        await update_course(db, course_id, metadata, require_playable=False)
        return course_id
    row = TrainingCenterCourse(title=title, summary=summary, status=status, sort_order=sort_order)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row.id


async def save_outline(db: AsyncSession, course_id: str, revision: str, lessons: list[OutlineLesson]) -> str:
    """Check the local and shared revisions before committing any metadata changes."""
    course = await _course(db, course_id, lock=True)
    stmt = select(TrainingCenterLesson).where(TrainingCenterLesson.course_id == course_id)
    catalog = (await db.scalars(stmt.execution_options(populate_existing=True))).all()
    try:
        if course_id == COURSE_ID:
            updated = apply_outline(course, catalog, revision, lessons)
            await asyncio.to_thread(publish_outline, revision, lessons)
        else:
            updated = await save_curriculum(db, course, catalog, revision, lessons)
    except TrainingCenterError:
        await db.rollback()
        raise
    await db.commit()
    return updated


async def save_course_cover(db: AsyncSession, course_id: str, raw: bytes, *, thumbnail_key: str = "") -> None:
    """Store a cover and, for a shared course, record that key in the catalog."""
    row = await _course(db, course_id, lock=True)
    content = raw if thumbnail_key else await asyncio.to_thread(prepare_cover, raw)
    key = cover_object_key(row.id, content)
    if not cover_key_allowed(key, row.id) or (thumbnail_key and thumbnail_key != key):
        raise TrainingCenterError("bad_cover")
    if not thumbnail_key and not await asyncio.to_thread(
        upload_bytes, content, key, content_type="image/webp", log_prefix="[TrainingCenter]"
    ):
        raise TrainingCenterError("cover_failed")
    if await is_shared_course(db, row.id):
        pushed = await asyncio.to_thread(push_shared_course, row.id, cover_key=key)
        if pushed != "updated":
            raise TrainingCenterError("cover_failed")
    row.cover_key = key
    row.updated_at = _now()
    await db.commit()


async def read_course_cover(db: AsyncSession, course_id: str, *, author: bool) -> tuple[bytes, str]:
    """Cover bytes for a course this person may see."""
    await ensure_shared_catalog(db)
    row = await _course(db, course_id)
    if not author and row.status != "published":
        raise TrainingCenterError("not_found")
    key = (row.cover_key or "").strip()
    if not cover_key_allowed(key, row.id):
        raise TrainingCenterError("not_found")
    await release_open_transaction(db)
    raw = await asyncio.to_thread(get_object_bytes, key, max_bytes=MAX_COVER_BYTES + 1, log_prefix="[TrainingCenter]")
    if not raw:
        raise TrainingCenterError("not_found")
    return raw, await asyncio.to_thread(cover_type, raw)


async def delete_course(db: AsyncSession, course_id: str) -> None:
    """Only local courses can be deleted here; deleting a mirror would erase watches."""
    await _course(db, course_id, lock=True)
    if await is_shared_course(db, course_id):
        raise TrainingCenterError("shared_course")
    if await has_studio_jobs(db, course_id):
        raise TrainingCenterError("not_ready")
    await db.execute(delete(TrainingCenterCourse).where(TrainingCenterCourse.id == course_id))
    await db.commit()


async def save_lesson(
    db: AsyncSession,
    *,
    course_id: str,
    title: str,
    vod_media_id: str,
    duration_ms: int,
    status: str,
    sort_order: int,
    lesson_id: str | None,
) -> str:
    """Create or update a lesson. An unknown cloud video is rejected."""
    await _course(db, course_id, lock=True)
    if await is_shared_course(db, course_id) or await has_studio_jobs(db, course_id):
        raise TrainingCenterError("shared_course")
    media_id = vod_media_id.strip() or None
    length = duration_ms
    if media_id:
        media_id, length = await _duration_from_media(db, media_id, duration_ms)
    if status == STATUS_PUBLISHED:
        if not media_id:
            raise TrainingCenterError("no_video")
        if length <= 0:
            raise TrainingCenterError("bad_duration")
    if lesson_id:
        row = await _lesson(db, lesson_id)
        if row.course_id != course_id:
            raise TrainingCenterError("not_found")
    else:
        row = TrainingCenterLesson(course_id=course_id)
        db.add(row)
    row.title = title
    row.vod_media_id = media_id
    row.duration_ms = length
    row.status = status
    row.sort_order = sort_order
    await db.commit()
    await db.refresh(row)
    return row.id


async def delete_lesson(db: AsyncSession, lesson_id: str) -> None:
    """Remove a lesson, its chapters, and its watch rows."""
    lesson = await _lesson(db, lesson_id)
    if object_key_allowed(lesson.object_key or ""):
        raise TrainingCenterError("shared_course")
    await db.execute(delete(TrainingCenterLesson).where(TrainingCenterLesson.id == lesson_id))
    await db.commit()


async def replace_chapters(db: AsyncSession, lesson_id: str, chapters: list[tuple[str, int]]) -> None:
    """Replace the dots on the play line."""
    lesson = await _lesson(db, lesson_id)
    markers = [{"title": title, "start_ms": start_ms} for title, start_ms in chapters]
    if object_key_allowed(lesson.object_key or ""):
        await asyncio.to_thread(publish_chapters, lesson.course_id, lesson_id, markers)
    await mirror_chapters(db, lesson_id, markers)
    await db.commit()


async def save_settings(
    db: AsyncSession,
    *,
    certificate_title: str,
    issuer_name: str,
    watch_percent: int,
    template_id: str = "classic",
    serial_prefix: str = DEFAULT_SERIAL_PREFIX,
) -> None:
    """Certificate wording and the required watch share."""
    row = await ensure_settings(db)
    row.certificate_title = certificate_title
    row.issuer_name = issuer_name
    row.template_id = template_id
    row.serial_prefix = serial_prefix
    row.watch_percent = watch_percent
    await db.commit()


async def _visible_lesson(
    db: AsyncSession, lesson_id: str, *, author: bool
) -> tuple[TrainingCenterLesson, TrainingCenterCourse, TrainingCenterSettings]:
    lesson = await _lesson(db, lesson_id)
    course = await _course(db, lesson.course_id)
    if not author and (lesson.status != "published" or course.status != "published"):
        raise TrainingCenterError("not_found")
    settings = await ensure_settings(db)
    return lesson, course, settings


async def lesson_detail(db: AsyncSession, user_id: int, lesson_id: str, *, author: bool) -> dict[str, Any]:
    """One lesson, its chapters, and this teacher's clock."""
    await ensure_shared_catalog(db)
    lesson, course, settings = await _visible_lesson(db, lesson_id, author=author)
    chapters = list(
        (
            await db.execute(
                select(TrainingCenterChapter)
                .where(TrainingCenterChapter.lesson_id == lesson.id)
                .order_by(TrainingCenterChapter.start_ms)
            )
        )
        .scalars()
        .all()
    )
    watch = await db.get(TrainingCenterWatch, (user_id, lesson.id))
    body = _lesson_payload(course, lesson, chapters, watch, settings.watch_percent, include_media=author)
    body["course_title"] = course.title
    return body


async def _shared_file(db: AsyncSession, lesson_id: str, *, author: bool) -> tuple[str, dict[str, Any], int]:
    """Resolve a visible shared MP4, its effective outline fields and watch setting."""
    await ensure_shared_catalog(db)
    lesson, course, settings = await _visible_lesson(db, lesson_id, author=author)
    key = (lesson.object_key or "").strip()
    if not object_key_allowed(key, course.id):
        raise TrainingCenterError("no_video")
    return key, lesson_fields(course, lesson), settings.watch_percent


async def lesson_media_source(db: AsyncSession, lesson_id: str, *, author: bool) -> tuple[str, int, str]:
    """Validated internal source for timed study material; never expose the key to the client."""
    key, fields, _ = await _shared_file(db, lesson_id, author=author)
    if fields["duration_ms"] <= 0:
        raise TrainingCenterError("no_video")
    return key, fields["duration_ms"], fields["title"]


async def lesson_playlist(db: AsyncSession, lesson_id: str, *, author: bool, quality: str = "") -> str:
    """Playlist whose key and segments are this server, not COS."""
    key, _, _ = await _shared_file(db, lesson_id, author=author)
    await release_open_transaction(db)
    text = await asyncio.to_thread(playback_playlist, key, quality)
    if text is None:
        raise TrainingCenterError("no_video")
    return text


async def lesson_key(db: AsyncSession, lesson_id: str, *, author: bool, quality: str = "") -> bytes:
    """AES-128 key for one lesson. The browser never receives a COS address."""
    key, _, _ = await _shared_file(db, lesson_id, author=author)
    await release_open_transaction(db)
    raw = await asyncio.to_thread(read_hls_key, hls_prefix(key, quality))
    if raw is None:
        raise TrainingCenterError("no_video")
    return raw


async def lesson_segment_object_key(
    db: AsyncSession,
    user_id: int,
    lesson_id: str,
    name: str,
    *,
    author: bool,
    quality: str = "",
) -> str:
    """COS key of one segment inside the watch window. Playlists and keys are not segments."""
    if not segment_name_ok(name):
        raise TrainingCenterError("not_found")
    key, fields, percent = await _shared_file(db, lesson_id, author=author)
    prefix = hls_prefix(key, quality)
    watch = await db.get(TrainingCenterWatch, (user_id, lesson_id))
    rule = LessonRequirement.from_fields(fields, percent)
    clock = rule.clock(watch)
    await release_open_transaction(db)
    parsed = await asyncio.to_thread(load_hls_playlist, prefix)
    if parsed is None or name not in parsed.starts or not prefix:
        raise TrainingCenterError("not_found")
    if not segment_allowed(parsed.starts[name], clock, rule.duration_ms):
        raise TrainingCenterError("ahead")
    return f"{prefix}{name}"


async def open_lesson_segment(
    db: AsyncSession,
    user_id: int,
    lesson_id: str,
    name: str,
    *,
    author: bool,
    quality: str = "",
) -> Any:
    """A readable segment body for a permitted playback or replay window."""
    object_key = await lesson_segment_object_key(db, user_id, lesson_id, name, author=author, quality=quality)
    folder, _, name = object_key.rpartition("/")
    handle = await asyncio.to_thread(open_hls_segment, f"{folder}/", name)
    if handle is None:
        raise TrainingCenterError("no_video")
    return handle


async def play_lesson(db: AsyncSession, lesson_id: str, *, author: bool) -> dict[str, Any]:
    """A short-lived Tencent play token. The FileId never comes from the browser."""
    await ensure_shared_catalog(db)
    lesson, _course_row, _settings = await _visible_lesson(db, lesson_id, author=author)
    if playback_kind(lesson) == "file":
        raise TrainingCenterError("no_video")
    if not lesson.vod_media_id:
        raise TrainingCenterError("no_video")
    media = await db.get(VodMedia, lesson.vod_media_id)
    if media is None:
        raise TrainingCenterError("no_video")
    try:
        token = issue_play_token(media)
    except TencentVodNotConfiguredError as exc:
        raise TrainingCenterError("vod_unconfigured") from exc
    return token


def _record_activity(
    db: AsyncSession,
    row: TrainingCenterWatch,
    clock: WatchClock,
    now: datetime,
    rule: LessonRequirement,
    previous_ms: int,
) -> None:
    """Capture transitions against the locked, pre-beat row, not the incoming playhead."""
    if clock.credited_ms <= previous_ms:
        return
    row.last_activity_at = now
    kinds = []
    if row.last_activity_session_id != clock.session_id:
        kinds.append("started" if previous_ms == 0 else "resumed")
        row.last_activity_session_id = clock.session_id
    if previous_ms < rule.need <= clock.credited_ms and rule.quiz_satisfied(row):
        kinds.append("completed")
    for kind in kinds:
        db.add(
            TrainingCenterActivity(
                user_id=row.user_id,
                lesson_id=row.lesson_id,
                kind=kind,
                occurred_at=now,
                position_ms=clock.last_position_ms,
                credited_ms=clock.credited_ms,
            )
        )


def _apply_row(row: TrainingCenterWatch, decision_clock: WatchClock, *, release: bool) -> None:
    # Shortening a lesson must not erase time earned before the edit.
    if decision_clock.watched_ranges is None:
        row.credited_ms = max(row.credited_ms, decision_clock.credited_ms)
    else:
        row.watched_ranges = [list(pair) for pair in decision_clock.watched_ranges]
        row.credited_ms = decision_clock.credited_ms
    row.max_position_ms = decision_clock.max_position_ms
    row.last_position_ms = decision_clock.last_position_ms
    row.session_id = "" if release else decision_clock.session_id
    if release or decision_clock.last_beat_ms is None:
        row.last_beat_at = None
    else:
        row.last_beat_at = datetime.fromtimestamp(decision_clock.last_beat_ms / 1000, tz=UTC)


async def _reserve_playback(db: AsyncSession, user_id: int, lesson_id: str) -> datetime:
    """Serialize the learner's first beats across lessons, including rows not yet created."""
    if db.get_bind().dialect.name == "postgresql":
        lock_key = func.hashtextextended(f"training-center:playback:{user_id}", 0)
        await db.execute(select(func.pg_advisory_xact_lock(lock_key)))
    now = _now()
    active = select(TrainingCenterWatch.lesson_id).where(
        TrainingCenterWatch.user_id == user_id,
        TrainingCenterWatch.lesson_id != lesson_id,
        TrainingCenterWatch.session_id != "",
        TrainingCenterWatch.last_beat_at > now - timedelta(milliseconds=STALE_MS),
    )
    if await db.scalar(active.limit(1)):
        raise TrainingCenterError("session_held")
    return now


async def beat_lesson(
    db: AsyncSession,
    user_id: int,
    lesson_id: str,
    *,
    author: bool,
    session_id: str,
    position_ms: int,
    release: bool = False,
    seek: bool = False,
    map_target_ms: int | None = None,
    rate_percent: int = 100,
) -> dict[str, Any]:
    """Move the watch clock. A second open tab is refused until the first one goes quiet."""
    await ensure_shared_catalog(db)
    lesson, course, settings = await _visible_lesson(db, lesson_id, author=author)
    rule = LessonRequirement.from_fields(lesson_fields(course, lesson), settings.watch_percent)
    if map_target_ms is not None and (
        not rule.unique_coverage or not seek or release or not 0 <= map_target_ms < rule.duration_ms
    ):
        raise TrainingCenterError("stale_map")
    now = await _reserve_playback(db, user_id, lesson.id)
    row = await db.get(TrainingCenterWatch, (user_id, lesson.id), with_for_update=True, populate_existing=True)
    if release and (row is None or not row.session_id):
        # A late pagehide retry must not replace a newer session's saved bookmark.
        progress = rule.payload(row)
        return {"accepted": True, "snap_to_ms": None, **progress}
    if row is None:
        row = TrainingCenterWatch(user_id=user_id, lesson_id=lesson.id)
        db.add(row)
        try:
            await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            raise TrainingCenterError("session_held") from exc
    if release and row.session_id != session_id:
        raise TrainingCenterError("session_held")
    clock = rule.clock(row)
    decision = apply_beat(
        clock,
        int(now.timestamp() * 1000),
        session_id,
        position_ms,
        rule.duration_ms,
        seek=seek,
        map_target_ms=map_target_ms,
        rate_percent=rate_percent,
    )
    if not decision.accepted:
        raise TrainingCenterError("session_held")
    _record_activity(db, row, decision.clock, now, rule, clock.credited_ms)
    _apply_row(row, decision.clock, release=release)
    progress = rule.payload(row)
    await db.commit()
    return {"accepted": True, "snap_to_ms": decision.snap_to_ms, **progress}


async def _published_requirements(db: AsyncSession, watch_percent: int) -> dict[str, LessonRequirement]:
    stmt = (
        select(TrainingCenterLesson, TrainingCenterCourse)
        .join(TrainingCenterCourse, TrainingCenterLesson.course_id == TrainingCenterCourse.id)
        .where(TrainingCenterCourse.status == "published", TrainingCenterLesson.status == "published")
    )
    return {
        lesson.id: LessonRequirement.from_fields(lesson_fields(course, lesson), watch_percent)
        for lesson, course in await db.execute(stmt)
    }


async def _active_certificate(db: AsyncSession, user_id: int, *, for_pdf: bool = False) -> CertCertificate | None:
    stmt = (
        select(CertCertificate)
        .where(
            CertCertificate.user_id == user_id,
            CertCertificate.exam_id == SEED_EXAM_ID,
            CertCertificate.status == "active",
        )
        .order_by(CertCertificate.issued_at.desc(), CertCertificate.public_number.desc())
        .limit(1)
    )
    if for_pdf:
        stmt = stmt.with_for_update(read=True)
    return await db.scalar(stmt)


@dataclass(frozen=True)
class _CourseCompletion:
    """Keep the watch requirements used for the gate and the printed hours together."""

    settings: TrainingCenterSettings
    lesson_total: int
    lesson_done: int
    required_ms: int

    @property
    def hours_ready(self) -> bool:
        """An empty catalog cannot award a completion certificate."""
        return 0 < self.lesson_total == self.lesson_done


async def _course_completion(db: AsyncSession, user_id: int) -> _CourseCompletion:
    await ensure_shared_catalog(db)
    settings = await ensure_settings(db)
    lessons = await _published_requirements(db, settings.watch_percent)
    watches = await _watches(db, user_id)
    done = sum(rule.complete(watches.get(lesson_id)) for lesson_id, rule in lessons.items())
    return _CourseCompletion(settings, len(lessons), done, sum(rule.need for rule in lessons.values()))


async def certificate_status(db: AsyncSession, user_id: int) -> dict[str, Any]:
    """Hours and the exam, side by side. The PDF waits for both."""
    progress = await _course_completion(db, user_id)
    certificate = await _active_certificate(db, user_id)
    exam_passed = certificate is not None
    return {
        "lesson_total": progress.lesson_total,
        "lesson_done": progress.lesson_done,
        "hours_ready": progress.hours_ready,
        "exam_passed": exam_passed,
        "ready": progress.hours_ready and exam_passed,
        "certificate_number": None if certificate is None else certificate.public_number,
        "holder_name": None if certificate is None else certificate.holder_name,
    }


async def certificate_pdf(db: AsyncSession, user_id: int) -> bytes:
    """The PDF. Missing hours or a missing pass is not a file."""
    progress = await _course_completion(db, user_id)
    if not progress.hours_ready:
        raise TrainingCenterError("not_ready")
    certificate = await _active_certificate(db, user_id, for_pdf=True)
    if certificate is None or not certificate.public_number:
        raise TrainingCenterError("not_ready")
    issued = certificate.issued_at
    if issued.tzinfo is None:
        issued = issued.replace(tzinfo=UTC)
    return await asyncio.to_thread(
        build_certificate_pdf,
        title=certificate.certificate_title or progress.settings.certificate_title,
        template_id=certificate.template_id or "classic",
        holder_name=certificate.holder_name,
        number=certificate.public_number,
        issued_on=issued.astimezone(_BEIJING).strftime("%Y-%m-%d"),
        hours_label=f"完成学时  {progress.required_ms / 3_600_000:.1f}",
        issuer=certificate.issuer_name or progress.settings.issuer_name,
    )
