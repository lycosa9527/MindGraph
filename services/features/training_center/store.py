"""Courses, the watch clock, and the certificate gate."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.certification import CertCertificate
from models.domain.training_center import (
    SETTINGS_ID,
    TrainingCenterChapter,
    TrainingCenterCourse,
    TrainingCenterLesson,
    TrainingCenterSettings,
    TrainingCenterWatch,
)
from models.domain.vod import VodMedia
from services.features.training_center.credit import (
    WatchClock,
    apply_beat,
    lesson_complete,
    required_ms,
)
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.pdf import build_certificate_pdf
from services.features.vod.catalog import issue_play_token
from services.features.vod.credentials import TencentVodNotConfiguredError

_BEIJING = timezone(timedelta(hours=8))
_DEFAULT_TITLE = "人工智能素养培训证书"
_DEFAULT_ISSUER = "北京思源智教科技有限公司"


def _now() -> datetime:
    return datetime.now(UTC)


def _ms(value: datetime | None) -> int | None:
    if value is None:
        return None
    aware = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return int(aware.timestamp() * 1000)


def _clock(row: TrainingCenterWatch | None) -> WatchClock:
    if row is None:
        return WatchClock(0, 0, 0, None, "")
    return WatchClock(
        credited_ms=row.credited_ms,
        max_position_ms=row.max_position_ms,
        last_position_ms=row.last_position_ms,
        last_beat_ms=_ms(row.last_beat_at),
        session_id=row.session_id,
    )


async def ensure_settings(db: AsyncSession) -> TrainingCenterSettings:
    """The certificate wording. Inserted once."""
    row = await db.get(TrainingCenterSettings, SETTINGS_ID)
    if row is not None:
        return row
    row = TrainingCenterSettings(
        id=SETTINGS_ID,
        certificate_title=_DEFAULT_TITLE,
        issuer_name=_DEFAULT_ISSUER,
        watch_percent=90,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


def _chapter_payload(row: TrainingCenterChapter) -> dict[str, Any]:
    return {"id": row.id, "title": row.title, "start_ms": row.start_ms}


def _lesson_payload(
    lesson: TrainingCenterLesson,
    chapters: list[TrainingCenterChapter],
    watch: TrainingCenterWatch | None,
    watch_percent: int,
    *,
    include_media: bool,
) -> dict[str, Any]:
    credited = 0 if watch is None else watch.credited_ms
    need = required_ms(lesson.duration_ms, watch_percent)
    body: dict[str, Any] = {
        "id": lesson.id,
        "title": lesson.title,
        "duration_ms": lesson.duration_ms,
        "status": lesson.status,
        "sort_order": lesson.sort_order,
        "credited_ms": credited,
        "max_position_ms": 0 if watch is None else watch.max_position_ms,
        "required_ms": need,
        "complete": lesson_complete(credited, lesson.duration_ms, watch_percent),
        "has_video": bool(lesson.vod_media_id),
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
    settings = await ensure_settings(db)
    courses, by_course, by_lesson = await _load_tree(db)
    watches = await _watches(db, user_id)
    items: list[dict[str, Any]] = []
    for course in courses:
        if not author and course.status != "published":
            continue
        lesson_rows = []
        for lesson in by_course.get(course.id, []):
            if not author and lesson.status != "published":
                continue
            lesson_rows.append(
                _lesson_payload(
                    lesson,
                    by_lesson.get(lesson.id, []),
                    watches.get(lesson.id),
                    settings.watch_percent,
                    include_media=author,
                )
            )
        items.append(
            {
                "id": course.id,
                "title": course.title,
                "summary": course.summary,
                "status": course.status,
                "sort_order": course.sort_order,
                "lessons": lesson_rows,
            }
        )
    body: dict[str, Any] = {"author": author, "watch_percent": settings.watch_percent, "courses": items}
    if author:
        body["settings"] = {
            "certificate_title": settings.certificate_title,
            "issuer_name": settings.issuer_name,
            "watch_percent": settings.watch_percent,
        }
    return body


async def _course(db: AsyncSession, course_id: str) -> TrainingCenterCourse:
    row = await db.get(TrainingCenterCourse, course_id)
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
    """Create or update a course."""
    if course_id:
        row = await _course(db, course_id)
    else:
        row = TrainingCenterCourse(
            title=title,
            summary=summary,
            status=status,
            sort_order=sort_order,
            updated_at=_now(),
        )
        db.add(row)
    row.title = title
    row.summary = summary
    row.status = status
    row.sort_order = sort_order
    row.updated_at = _now()
    await db.commit()
    await db.refresh(row)
    return row.id


async def delete_course(db: AsyncSession, course_id: str) -> None:
    """Remove a course and the lessons that belong to it."""
    await _course(db, course_id)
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
    await _course(db, course_id)
    media_id = vod_media_id.strip() or None
    length = duration_ms
    if media_id:
        media_id, length = await _duration_from_media(db, media_id, duration_ms)
    if lesson_id:
        row = await _lesson(db, lesson_id)
        if row.course_id != course_id:
            raise TrainingCenterError("not_found")
    else:
        row = TrainingCenterLesson(
            course_id=course_id,
            title=title,
            duration_ms=length,
            status=status,
            sort_order=sort_order,
        )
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
    await _lesson(db, lesson_id)
    await db.execute(delete(TrainingCenterLesson).where(TrainingCenterLesson.id == lesson_id))
    await db.commit()


async def replace_chapters(db: AsyncSession, lesson_id: str, chapters: list[tuple[str, int]]) -> None:
    """Replace the dots on the play line."""
    await _lesson(db, lesson_id)
    await db.execute(delete(TrainingCenterChapter).where(TrainingCenterChapter.lesson_id == lesson_id))
    for index, (title, start_ms) in enumerate(chapters):
        db.add(TrainingCenterChapter(lesson_id=lesson_id, title=title, start_ms=start_ms, sort_order=index))
    await db.commit()


async def save_settings(db: AsyncSession, *, certificate_title: str, issuer_name: str, watch_percent: int) -> None:
    """Certificate wording and the required watch share."""
    row = await ensure_settings(db)
    row.certificate_title = certificate_title
    row.issuer_name = issuer_name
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
    body = _lesson_payload(lesson, chapters, watch, settings.watch_percent, include_media=author)
    body["course_title"] = course.title
    return body


async def play_lesson(db: AsyncSession, lesson_id: str, *, author: bool) -> dict[str, Any]:
    """A short-lived Tencent play token. The FileId never comes from the browser."""
    lesson, _course_row, _settings = await _visible_lesson(db, lesson_id, author=author)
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


def _apply_row(row: TrainingCenterWatch, decision_clock: WatchClock) -> None:
    row.credited_ms = decision_clock.credited_ms
    row.max_position_ms = decision_clock.max_position_ms
    row.last_position_ms = decision_clock.last_position_ms
    row.session_id = decision_clock.session_id
    if decision_clock.last_beat_ms is None:
        row.last_beat_at = None
    else:
        row.last_beat_at = datetime.fromtimestamp(decision_clock.last_beat_ms / 1000, tz=UTC)


async def beat_lesson(
    db: AsyncSession,
    user_id: int,
    lesson_id: str,
    *,
    author: bool,
    session_id: str,
    position_ms: int,
) -> dict[str, Any]:
    """Move the watch clock. A second open tab is refused until the first one goes quiet."""
    lesson, _course_row, settings = await _visible_lesson(db, lesson_id, author=author)
    row = await db.get(TrainingCenterWatch, (user_id, lesson.id), with_for_update=True)
    if row is None:
        row = TrainingCenterWatch(user_id=user_id, lesson_id=lesson.id)
        db.add(row)
        try:
            await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            raise TrainingCenterError("session_held") from exc
    decision = apply_beat(_clock(row), int(_now().timestamp() * 1000), session_id, position_ms, lesson.duration_ms)
    if not decision.accepted:
        raise TrainingCenterError("session_held")
    _apply_row(row, decision.clock)
    await db.commit()
    return {
        "accepted": True,
        "snap_to_ms": decision.snap_to_ms,
        "credited_ms": decision.clock.credited_ms,
        "max_position_ms": decision.clock.max_position_ms,
        "required_ms": required_ms(lesson.duration_ms, settings.watch_percent),
        "complete": lesson_complete(decision.clock.credited_ms, lesson.duration_ms, settings.watch_percent),
    }


async def _published_lessons(db: AsyncSession) -> list[TrainingCenterLesson]:
    published = select(TrainingCenterCourse).where(TrainingCenterCourse.status == "published")
    courses = (await db.execute(published)).scalars().all()
    course_ids = [row.id for row in courses]
    if not course_ids:
        return []
    rows = (
        (
            await db.execute(
                select(TrainingCenterLesson).where(
                    TrainingCenterLesson.course_id.in_(course_ids),
                    TrainingCenterLesson.status == "published",
                )
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


async def _active_certificate(db: AsyncSession, user_id: int) -> CertCertificate | None:
    stmt = (
        select(CertCertificate)
        .where(CertCertificate.user_id == user_id, CertCertificate.status == "active")
        .order_by(CertCertificate.issued_at.desc())
    )
    return (await db.execute(stmt)).scalars().first()


async def certificate_status(db: AsyncSession, user_id: int) -> dict[str, Any]:
    """Hours and the exam, side by side. The PDF waits for both."""
    settings = await ensure_settings(db)
    lessons = await _published_lessons(db)
    watches = await _watches(db, user_id)
    certificate = await _active_certificate(db, user_id)
    done = 0
    for lesson in lessons:
        watch = watches.get(lesson.id)
        credited = 0 if watch is None else watch.credited_ms
        if lesson_complete(credited, lesson.duration_ms, settings.watch_percent):
            done += 1
    hours_ready = bool(lessons) and done == len(lessons)
    exam_passed = certificate is not None
    return {
        "lesson_total": len(lessons),
        "lesson_done": done,
        "hours_ready": hours_ready,
        "exam_passed": exam_passed,
        "ready": hours_ready and exam_passed,
        "certificate_number": None if certificate is None else certificate.public_number,
        "holder_name": None if certificate is None else certificate.holder_name,
    }


def _hours_label(lessons: list[TrainingCenterLesson], watch_percent: int) -> str:
    total = sum(required_ms(lesson.duration_ms, watch_percent) for lesson in lessons)
    hours = total / 3_600_000
    return f"完成学时  {hours:.1f}"


async def certificate_pdf(db: AsyncSession, user_id: int) -> bytes:
    """The PDF. Missing hours or a missing pass is not a file."""
    status = await certificate_status(db, user_id)
    if not status["ready"] or not status["certificate_number"]:
        raise TrainingCenterError("not_ready")
    settings = await ensure_settings(db)
    certificate = await _active_certificate(db, user_id)
    if certificate is None:
        raise TrainingCenterError("not_ready")
    issued = certificate.issued_at
    if issued.tzinfo is None:
        issued = issued.replace(tzinfo=UTC)
    lessons = await _published_lessons(db)
    return build_certificate_pdf(
        title=settings.certificate_title,
        holder_name=certificate.holder_name,
        number=certificate.public_number,
        issued_on=issued.astimezone(_BEIJING).strftime("%Y-%m-%d"),
        hours_label=_hours_label(lessons, settings.watch_percent),
        issuer=settings.issuer_name,
    )
