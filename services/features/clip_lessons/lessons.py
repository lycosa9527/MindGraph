"""Organization lesson library, versioned editing, and recording lifecycle."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.clip_lesson import ClipLesson, ClipLessonChapter, ClipLessonComment, ClipLessonSlice
from models.domain.vod import VodMedia, generate_vod_uuid
from services.features.clip_lessons import snapshots, storage
from services.features.clip_lessons.catalog import ensure_shared_lessons
from services.features.clip_lessons.errors import ClipLessonError
from services.features.clip_lessons.rules import (
    ChapterDraft,
    SequenceBody,
    SliceInput,
    drop_chapters_outside,
    normalize_chapters,
    normalize_title,
    parse_lesson_id,
    require_manager,
    require_organization_id,
    validate_trim,
)
from services.features.clip_lessons.sequence import (
    legacy_sequence,
    load_slices,
    require_legacy_timeline,
    write_sequence,
)
from services.features.clip_lessons.serialize import lesson_payload, lesson_summary
from services.features.clip_lessons.storage import (
    clip_object_size,
    delete_object_key,
    lesson_video_key,
    local_video_file,
    presign_clip_get,
    presign_clip_put,
    video_media_type,
    write_local_video,
)
from services.features.vod.catalog import (
    VodCatalogError,
    delete_catalog_media,
    issue_play_token,
    issue_upload_signature,
    register_media,
)
from services.utils.error_types import DATABASE_ERRORS, SQLAlchemyError
from utils.auth.roles import is_school_admin
from utils.db.rls_context import RlsContext, scoped_rls_context
from utils.db.session_open import release_open_transaction, system_rls_session

logger = logging.getLogger(__name__)


async def display_name(db: AsyncSession, user_id: int) -> str:
    """Visible name for a user id, or an empty string when the row is hidden."""
    name = await db.scalar(select(User.name).where(User.id == user_id))
    if isinstance(name, str) and name.strip():
        return name.strip()
    return ""


async def lock_lesson(db: AsyncSession, org_id: int, lesson_id: str, *, writing: bool = False) -> None:
    """Serialize edits with completion, observations and worker checkpoints."""
    lock = func.pg_advisory_xact_lock if writing else func.pg_advisory_xact_lock_shared
    await db.scalar(select(lock(func.hashtextextended(f"clip:{org_id}:{lesson_id}", 0))))


async def get_visible_lesson(db: AsyncSession, user: User, lesson_id: str, *, writing: bool = False) -> ClipLesson:
    """Reviewers cannot use FOR UPDATE under RLS."""
    org_id = require_organization_id(user)
    parsed = parse_lesson_id(lesson_id)
    await lock_lesson(db, org_id, parsed, writing=writing)
    row = await db.scalar(
        select(ClipLesson)
        .where(ClipLesson.id == parsed, ClipLesson.organization_id == org_id)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise ClipLessonError("not_found", 404)
    return row


async def load_managed(db: AsyncSession, user: User, lesson_id: str) -> ClipLesson:
    """Lock a same-organization lesson for an administrator."""
    require_manager(user)
    return await get_visible_lesson(db, user, lesson_id, writing=True)


async def commit_shared(db: AsyncSession, user: User, lesson_id: str) -> None:
    """Commit first, then mirror the latest visible state under the actor's read lock."""
    await db.commit()
    if storage.uses_local_disk():
        return
    try:
        async with db.begin():
            latest = await get_visible_lesson(db, user, lesson_id)
            await snapshots.publish_shared(db, latest)
    except (ClipLessonError, *DATABASE_ERRORS) as exc:
        logger.warning("[ClipLesson] Shared snapshot skipped lesson=%s: %s", lesson_id, type(exc).__name__)


def _check_revision(row: ClipLesson, revision: int | None) -> None:
    if revision is None:
        if row.source_version or row.vod_media_id or row.local_video_key:
            raise ClipLessonError("revision_required", 422)
    elif row.revision != revision:
        raise ClipLessonError("revision_conflict", 409)


async def _chapters(db: AsyncSession, lesson_id: str) -> list[ClipLessonChapter]:
    result = await db.scalars(
        select(ClipLessonChapter).where(ClipLessonChapter.lesson_id == lesson_id).order_by(ClipLessonChapter.start_ms)
    )
    return list(result.all())


async def video_meta(db: AsyncSession, lesson: ClipLesson) -> tuple[str | None, int | None]:
    """Read only this lesson's org-matched catalog metadata from the system-only table."""
    if not lesson.vod_media_id or (lesson.local_video_key and storage.uses_local_disk()):
        return None, None
    async with scoped_rls_context(db, RlsContext.system_bootstrap()):
        result = await db.execute(
            select(VodMedia.status, VodMedia.duration_ms).where(
                VodMedia.id == lesson.vod_media_id, VodMedia.organization_id == lesson.organization_id
            )
        )
        meta = result.first()
        return (meta.status, meta.duration_ms) if meta else (None, None)


async def _detail(db: AsyncSession, user: User, row: ClipLesson) -> dict[str, object]:
    chapters = await _chapters(db, row.id)
    status, duration = await video_meta(db, row)
    return lesson_payload(
        row,
        owner_name=await display_name(db, int(row.owner_id)),
        viewer_id=int(user.id),
        can_manage=is_school_admin(user),
        slices=await load_slices(db, row.id),
        chapters=chapters,
        video_status=status,
        duration_ms=duration,
        video_storage="local" if storage.uses_local_disk() else "cos",
    )


async def list_lessons(db: AsyncSession, user: User) -> list[dict[str, object]]:
    """Lessons in the caller's organization, newest first."""
    org_id = require_organization_id(user)
    await ensure_shared_lessons(org_id, int(user.id), is_school_admin(user))
    durations: dict[str, int] = {}
    timeline = (
        select(
            ClipLessonSlice.lesson_id,
            func.count().label("total"),
            func.count().filter(ClipLessonSlice.end_ms.is_(None)).label("open_count"),
            func.sum(func.coalesce(ClipLessonSlice.end_ms, 0) - ClipLessonSlice.start_ms).label("offset_ms"),
        )
        .group_by(ClipLessonSlice.lesson_id)
        .subquery()
    )
    discussions = (
        select(ClipLessonComment.lesson_id, func.count().label("total"))
        .where(ClipLessonComment.is_deleted.is_(False), ClipLessonComment.parent_id.is_(None))
        .group_by(ClipLessonComment.lesson_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(
                ClipLesson,
                User.name,
                timeline.c.total,
                timeline.c.open_count,
                timeline.c.offset_ms,
                discussions.c.total,
            )
            .outerjoin(User, User.id == ClipLesson.owner_id)
            .outerjoin(timeline, timeline.c.lesson_id == ClipLesson.id)
            .outerjoin(discussions, discussions.c.lesson_id == ClipLesson.id)
            .where(ClipLesson.organization_id == org_id)
            .order_by(ClipLesson.updated_at.desc())
        )
    ).all()
    media_ids = [
        row.vod_media_id
        for row, _, _, opened, _, _ in rows
        if opened and row.vod_media_id and not (row.local_video_key and storage.uses_local_disk())
    ]
    if media_ids:
        async with scoped_rls_context(db, RlsContext.system_bootstrap()):
            result = await db.execute(
                select(VodMedia.id, VodMedia.duration_ms).where(
                    VodMedia.organization_id == org_id, VodMedia.id.in_(media_ids)
                )
            )
            durations = {key: value for key, value in result if value}
    payloads: list[dict[str, object]] = []
    for row, owner, count, opened, offset, roots in rows:
        duration = durations.get(row.vod_media_id or "")
        total = None if not count or (opened and not duration) else offset + opened * (duration or 0)
        payloads.append(
            lesson_summary(
                row,
                owner_name=(owner or "").strip(),
                viewer_id=int(user.id),
                can_manage=is_school_admin(user),
                slice_count=count or 0,
                discussion_count=roots or 0,
                sequence_duration_ms=total,
            )
        )
    return payloads


async def create_lesson(db: AsyncSession, user: User, title: str) -> dict[str, object]:
    """Open an empty lesson for a school administrator."""
    org_id = require_manager(user)
    now = datetime.now(UTC)
    row = ClipLesson(
        organization_id=org_id,
        owner_id=int(user.id),
        title=normalize_title(title),
        trim_start_ms=0,
        preview_status="none",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    await db.flush()
    payload = await _detail(db, user, row)
    await commit_shared(db, user, row.id)
    return payload


async def get_lesson_detail(db: AsyncSession, user: User, lesson_id: str) -> dict[str, object]:
    """One lesson visible to the caller's organization."""
    row = await get_visible_lesson(db, user, lesson_id)
    return await _detail(db, user, row)


async def _save_edit(db: AsyncSession, user: User, row: ClipLesson) -> dict[str, object]:
    row.revision += 1
    row.updated_at = datetime.now(UTC)
    await db.flush()
    payload = await _detail(db, user, row)
    await commit_shared(db, user, row.id)
    return payload


async def save_sequence(db: AsyncSession, user: User, lesson_id: str, body: SequenceBody) -> dict[str, object]:
    """Save the ordered sequence and title together against the last seen revision."""
    row = await load_managed(db, user, lesson_id)
    _check_revision(row, body.revision)
    if body.slices and not (row.vod_media_id or row.local_video_key):
        raise ClipLessonError("video_missing", 409)
    _, duration = await video_meta(db, row)
    row.title = normalize_title(body.title)
    await write_sequence(db, row, body.slices, duration)
    return await _save_edit(db, user, row)


async def rename_lesson(db: AsyncSession, user: User, lesson_id: str, title: str) -> dict[str, object]:
    """Administrator renames the lesson."""
    row = await load_managed(db, user, lesson_id)
    row.title = normalize_title(title)
    return await _save_edit(db, user, row)


async def _replace_chapter_rows(db: AsyncSession, lesson: ClipLesson, drafts: list[ChapterDraft]) -> None:
    existing = await _chapters(db, lesson.id)
    for row in existing:
        await db.delete(row)
    await db.flush()
    for draft in drafts:
        db.add(
            ClipLessonChapter(
                lesson_id=lesson.id,
                title=draft.title,
                start_ms=draft.start_ms,
            )
        )


async def set_trim(
    db: AsyncSession,
    user: User,
    lesson_id: str,
    start_ms: int,
    end_ms: int | None,
) -> dict[str, object]:
    """Save the playback window and drop chapters that fall outside it."""
    row = await load_managed(db, user, lesson_id)
    start, end = validate_trim(start_ms, end_ms)
    current = [ChapterDraft(title=chapter.title, start_ms=chapter.start_ms) for chapter in await _chapters(db, row.id)]
    previous = await require_legacy_timeline(db, row, current)
    kept = drop_chapters_outside(current, start, end)
    row.trim_start_ms = start
    row.trim_end_ms = end
    _, duration = await video_meta(db, row)
    await write_sequence(db, row, legacy_sequence(row, kept, previous), duration)
    await _replace_chapter_rows(db, row, kept)
    return await _save_edit(db, user, row)


async def replace_chapters(
    db: AsyncSession,
    user: User,
    lesson_id: str,
    drafts: list[ChapterDraft],
) -> dict[str, object]:
    """Replace the timeline. Every start must sit inside the current trim."""
    row = await load_managed(db, user, lesson_id)
    cleaned = normalize_chapters(drafts, int(row.trim_start_ms), row.trim_end_ms)
    current = [ChapterDraft(title=chapter.title, start_ms=chapter.start_ms) for chapter in await _chapters(db, row.id)]
    previous = await require_legacy_timeline(db, row, current)
    _, duration = await video_meta(db, row)
    await write_sequence(db, row, legacy_sequence(row, cleaned, previous), duration)
    await _replace_chapter_rows(db, row, cleaned)
    return await _save_edit(db, user, row)


_VIDEO_MAX_BYTES = 100 * 1024 * 1024
_COS_VIDEO_MAX_BYTES = 4 * 1024 * 1024 * 1024


def _cleanup_object(key: str) -> None:
    try:
        delete_object_key(key)
    except (OSError, ValueError) as exc:
        logger.warning("Clip lesson file cleanup skipped key=%s: %s", key, exc)


async def _replace_source(
    db: AsyncSession, user: User, row: ClipLesson, *, local_key: str | None = None, media_id: str | None = None
) -> dict[str, object]:
    old_key, old_media, org_id = row.local_video_key, row.vod_media_id, row.organization_id
    row.local_video_key = local_key
    row.vod_media_id = media_id
    row.source_version += 1
    row.finished_revision = None
    row.trim_start_ms = 0
    row.trim_end_ms = None
    await _replace_chapter_rows(db, row, [])
    await write_sequence(db, row, [SliceInput(id=uuid4(), title=row.title, start_ms=0, end_ms=None)])
    detail = await _save_edit(db, user, row)
    if old_key and old_key != local_key:
        _cleanup_object(old_key)
    if old_media and old_media != media_id:
        await _drop_media(old_media, org_id)
    return detail


async def store_local_video(
    db: AsyncSession,
    user: User,
    lesson_id: str,
    filename: str,
    data: bytes,
    revision: int | None,
) -> dict[str, object]:
    """Save the clip on this development machine and point the lesson at the file."""
    row = await load_managed(db, user, lesson_id)
    _check_revision(row, revision)
    if not storage.uses_local_disk():
        raise ClipLessonError("not_found", 404)
    if not data:
        raise ClipLessonError("video_invalid", 400)
    if len(data) > _VIDEO_MAX_BYTES:
        raise ClipLessonError("video_too_large", 413)
    suffix = Path(filename).suffix.lower()
    try:
        key = lesson_video_key(row.id, suffix)
    except ValueError as exc:
        raise ClipLessonError("video_invalid", 400) from exc
    try:
        write_local_video(key, data)
    except OSError as exc:
        _cleanup_object(key)
        raise ClipLessonError("video_store_failed", 503) from exc
    try:
        return await _replace_source(db, user, row, local_key=key)
    except (ClipLessonError, SQLAlchemyError):
        _cleanup_object(key)
        raise


async def sign_cos_upload(
    db: AsyncSession,
    user: User,
    lesson_id: str,
    filename: str,
    content_type: str,
    size_bytes: int,
) -> dict[str, object]:
    """Presigned PUT for a recording that will live on the shared COS prefix."""
    if storage.uses_local_disk():
        raise ClipLessonError("not_found", 404)
    if size_bytes <= 0 or size_bytes > _COS_VIDEO_MAX_BYTES:
        raise ClipLessonError("video_too_large", 413)
    row = await load_managed(db, user, lesson_id)
    suffix = Path(filename).suffix.lower()
    try:
        key = lesson_video_key(row.id, suffix)
        media_type = video_media_type(key)
    except ValueError as exc:
        raise ClipLessonError("video_invalid", 400) from exc
    supplied = content_type.split(";", 1)[0].strip().lower()
    if supplied and supplied not in {media_type, "application/octet-stream"}:
        raise ClipLessonError("video_invalid", 400)
    put_url = presign_clip_put(key, media_type)
    if not put_url:
        raise ClipLessonError("video_store_failed", 503)
    return {"put_url": put_url, "key": key, "headers": {"Content-Type": media_type}}


async def attach_cos_video(
    db: AsyncSession,
    user: User,
    lesson_id: str,
    key: str,
    revision: int | None,
) -> dict[str, object]:
    """Point the lesson at a recording that finished uploading to COS."""
    if storage.uses_local_disk():
        raise ClipLessonError("not_found", 404)
    row = await load_managed(db, user, lesson_id)
    _check_revision(row, revision)
    prefix = f"clip-lessons/{row.id}/"
    try:
        video_media_type(key)
    except ValueError as exc:
        raise ClipLessonError("video_invalid", 400) from exc
    if not key.startswith(prefix):
        raise ClipLessonError("video_invalid", 400)
    size = clip_object_size(key)
    if size is None:
        raise ClipLessonError("video_store_failed", 503)
    if size <= 0 or size > _COS_VIDEO_MAX_BYTES:
        delete_object_key(key)
        raise ClipLessonError("video_too_large", 413)
    return await _replace_source(db, user, row, local_key=key)


def local_video_response_path(row: ClipLesson) -> tuple[Path, str]:
    """File and content type for a development clip. Raises when it is missing."""
    if not storage.uses_local_disk() or not row.local_video_key:
        raise ClipLessonError("video_missing", 404)
    try:
        path = local_video_file(row.local_video_key)
        media_type = video_media_type(row.local_video_key)
    except ValueError as exc:
        raise ClipLessonError("video_missing", 404) from exc
    if not path.is_file():
        raise ClipLessonError("video_missing", 404)
    return path, media_type


async def sign_video_upload(db: AsyncSession, user: User, lesson_id: str) -> dict[str, object]:
    """One-time Tencent upload signature for the uploading school administrator."""
    require_manager(user)
    row = await get_visible_lesson(db, user, lesson_id)
    try:
        payload = issue_upload_signature(int(row.organization_id), int(user.id), generate_vod_uuid())
    except VodCatalogError as exc:
        raise ClipLessonError(exc.code, exc.http_status) from exc
    return payload


async def attach_video(
    db: AsyncSession,
    user: User,
    lesson_id: str,
    file_id: str,
    source_context: str,
    revision: int | None,
) -> dict[str, object]:
    """Register a finished Tencent upload and point the lesson at it."""
    require_manager(user)
    row = await get_visible_lesson(db, user, lesson_id)
    _check_revision(row, revision)
    org_id = int(row.organization_id)
    title = row.title
    expected = row.revision
    await release_open_transaction(db)
    # Registration can await Tencent. Do not lock the lesson until that completes.
    # The catalog insert and lesson replacement must commit or roll back together.
    try:
        async with scoped_rls_context(db, RlsContext.system_bootstrap()) as catalog:
            media = await register_media(
                catalog,
                organization_id=org_id,
                owner=user,
                file_id=file_id,
                title=title,
                source_context=source_context,
                refresh=True,
            )
            media_id = media.id
    except (VodCatalogError, IntegrityError) as exc:
        if isinstance(exc, IntegrityError):
            if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) != "uq_vod_media_org_file_id":
                raise
        elif exc.code != "file_id_exists":
            raise ClipLessonError(exc.code, exc.http_status) from exc
        # A simultaneous retry may have won the catalog unique constraint.
        await db.rollback()
        _check_revision(await get_visible_lesson(db, user, lesson_id), expected)
        raise ClipLessonError("file_id_exists", 409) from exc
    stored = await load_managed(db, user, lesson_id)
    _check_revision(stored, expected)
    return await _replace_source(db, user, stored, media_id=media_id)


async def _drop_media(media_id: str, org_id: int) -> None:
    try:
        async with system_rls_session() as catalog:
            row = await catalog.get(VodMedia, media_id)
            if row is None or row.organization_id != org_id:
                return
            if await catalog.scalar(select(ClipLesson.id).where(ClipLesson.vod_media_id == media_id).limit(1)):
                return
            await delete_catalog_media(catalog, row)
            await catalog.commit()
    except (VodCatalogError, SQLAlchemyError) as exc:
        logger.warning("Clip lesson video cleanup skipped media=%s: %s", media_id, exc)


def check_source(row: ClipLesson, version: int | None) -> None:
    """Do not serve a different recording to an already open player."""
    if version is not None and version != row.source_version:
        raise ClipLessonError("source_changed", 409)


async def play_lesson(
    db: AsyncSession, user: User, lesson_id: str, source_version: int | None = None
) -> dict[str, object]:
    """Play token for a lesson the caller's organization can see."""
    row = await get_visible_lesson(db, user, lesson_id)
    check_source(row, source_version)
    if row.local_video_key and storage.uses_local_disk():
        return {
            "mode": "local",
            "source_version": row.source_version,
            "url": f"/api/clip-teaching/{row.id}/video?source_version={row.source_version}",
        }
    if row.local_video_key:
        url = presign_clip_get(row.local_video_key)
        if not url:
            raise ClipLessonError("video_missing", 404)
        return {"mode": "local", "source_version": row.source_version, "url": url}
    if not row.vod_media_id:
        raise ClipLessonError("video_missing", 409)
    await release_open_transaction(db)
    async with system_rls_session() as catalog:
        media = await catalog.get(VodMedia, row.vod_media_id)
        if media is None or int(media.organization_id) != int(row.organization_id):
            raise ClipLessonError("video_missing", 404)
        try:
            token = issue_play_token(media)
        except VodCatalogError as exc:
            raise ClipLessonError(exc.code, exc.http_status) from exc
    return {**token, "source_version": row.source_version}


async def delete_lesson(db: AsyncSession, user: User, lesson_id: str) -> None:
    """Administrator deletes the lesson, private outputs, deck and private video."""
    row = await load_managed(db, user, lesson_id)
    org_id, stored_id = row.organization_id, row.id
    media_id = row.vod_media_id
    deck_key = row.deck_key
    preview_key = row.preview_pdf_key
    video_key = row.local_video_key
    await db.delete(row)
    await db.commit()
    await snapshots.delete_outputs(org_id, stored_id)
    if media_id:
        await _drop_media(media_id, org_id)
    for key in (deck_key, preview_key, video_key):
        if not key:
            continue
        _cleanup_object(key)
