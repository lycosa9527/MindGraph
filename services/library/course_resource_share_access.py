"""Expiry and unique-viewer limits for interactive-page share links.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.library_course_resources import LibraryCourseResource, LibraryCourseResourceViewer
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

SHARE_EXPIRED = "expired"
SHARE_FULL = "full"


def _aware(moment: datetime | None) -> datetime | None:
    """Treat naive timestamps as UTC."""
    if moment is None:
        return None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def course_share_block_reason(
    *,
    owner_id: int,
    viewer_id: int,
    expires_at: datetime | None,
    max_viewers: int | None,
    already_viewed: bool,
    viewer_count: int,
    now: datetime,
) -> str | None:
    """Return expired/full when this viewer cannot open the share link."""
    if viewer_id == owner_id:
        return None
    expiry = _aware(expires_at)
    current = _aware(now) or datetime.now(UTC)
    if expiry is not None and current >= expiry:
        return SHARE_EXPIRED
    if already_viewed:
        return None
    if max_viewers is not None and viewer_count >= max_viewers:
        return SHARE_FULL
    return None


async def load_course_resource_by_token(token: str) -> LibraryCourseResource | None:
    """Load a course resource by share token under system RLS."""
    try:
        async with system_rls_session() as db:
            return await db.scalar(select(LibraryCourseResource).where(LibraryCourseResource.share_token == token))
    except SQLAlchemyError as exc:
        logger.error("[CourseResource] token lookup failed: %s", exc)
        raise RuntimeError("course_resource_lookup_failed") from exc


async def _share_state(
    db: AsyncSession,
    resource_id: str,
    viewer_id: int,
    *,
    lock: bool,
) -> tuple[LibraryCourseResource, bool, str | None] | None:
    """Return the resource, whether this viewer was counted, and any block reason."""
    query = select(LibraryCourseResource).where(LibraryCourseResource.id == resource_id)
    if lock:
        query = query.with_for_update()
    row = await db.scalar(query)
    if row is None:
        return None
    viewed = await db.scalar(
        select(LibraryCourseResourceViewer.id).where(
            LibraryCourseResourceViewer.resource_id == row.id,
            LibraryCourseResourceViewer.user_id == viewer_id,
        )
    )
    count = await db.scalar(
        select(func.count())
        .select_from(LibraryCourseResourceViewer)
        .where(LibraryCourseResourceViewer.resource_id == row.id)
    )
    reason = course_share_block_reason(
        owner_id=row.user_id,
        viewer_id=viewer_id,
        expires_at=row.share_expires_at,
        max_viewers=row.share_max_viewers,
        already_viewed=viewed is not None,
        viewer_count=int(count or 0),
        now=datetime.now(UTC),
    )
    return row, viewed is not None, reason


async def _share_access_reason(
    resource_id: str,
    viewer_id: int,
    *,
    record: bool,
) -> str | None:
    """Return expired/full, optionally recording a new unique viewer."""
    if viewer_id <= 0 or not resource_id.strip():
        return SHARE_FULL
    try:
        async with system_rls_session() as db:
            loaded = await _share_state(db, resource_id, viewer_id, lock=False)
            if loaded is None:
                return SHARE_FULL
            row, already_viewed, reason = loaded
            if reason is not None:
                return reason
            if not record or viewer_id == row.user_id or already_viewed:
                return None
        async with system_rls_session() as db:
            loaded = await _share_state(db, resource_id, viewer_id, lock=True)
            if loaded is None:
                return SHARE_FULL
            row, already_viewed, reason = loaded
            if reason is not None:
                return reason
            if viewer_id != row.user_id and not already_viewed:
                db.add(
                    LibraryCourseResourceViewer(
                        resource_id=row.id,
                        user_id=viewer_id,
                        first_viewed_at=datetime.now(UTC),
                    )
                )
                try:
                    await db.commit()
                except IntegrityError:
                    await db.rollback()
            return None
    except SQLAlchemyError as exc:
        logger.error("[CourseResource] share access failed resource=%s: %s", resource_id, exc)
        raise RuntimeError("course_share_admit_failed") from exc


async def inspect_course_share(resource_id: str, viewer_id: int) -> str | None:
    """Return expired/full without recording a viewer."""
    return await _share_access_reason(resource_id, viewer_id, record=False)


async def admit_course_viewer(resource_id: str, viewer_id: int) -> str | None:
    """Record a unique viewer, or return expired/full when the link is closed."""
    return await _share_access_reason(resource_id, viewer_id, record=True)


async def course_viewer_counts(resource_ids: list[str]) -> dict[str, int]:
    """Return unique viewer counts keyed by course resource id."""
    if not resource_ids:
        return {}
    try:
        async with system_rls_session() as db:
            result = await db.execute(
                select(
                    LibraryCourseResourceViewer.resource_id,
                    func.count(),
                )
                .where(LibraryCourseResourceViewer.resource_id.in_(resource_ids))
                .group_by(LibraryCourseResourceViewer.resource_id)
            )
            return {str(resource_id): int(count) for resource_id, count in result.all()}
    except SQLAlchemyError as exc:
        logger.error("[CourseResource] viewer count failed: %s", exc)
        return {}
