"""Course Builder access to the online video library.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.training import TrainingCourse
from models.domain.vod import VOD_STATUS_READY, VodFolder, VodMedia, generate_vod_uuid
from services.features.training.courses.learner_access import learner_course_plays, published_media
from services.features.training.permissions import can_edit_training_course, can_lead_any_training
from services.features.training.session_store import get_session
from services.features.training.session_view import is_active_session
from services.features.vod.catalog import (
    VodCatalogError,
    delete_catalog_media,
    get_media,
    issue_play_token,
    issue_upload_signature,
    register_media,
    rename_media,
)
from services.features.vod.folders import create_folder, delete_folder, rename_folder, serialize_folder
from utils.auth.expert_invited_org_ids import load_expert_invited_org_ids
from utils.auth.roles import is_expert, is_platform_bd, is_superadmin

LIBRARY_LIMIT = 200


class TrainingVodError(Exception):
    """Training-scoped library or playback failure."""

    def __init__(self, code: str, http_status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status


async def author_org_scope(user: object) -> Optional[set[int]]:
    """Org ids an author may browse. None means every school."""
    if is_superadmin(user) or is_platform_bd(user):
        return None
    if is_expert(user):
        invited = await load_expert_invited_org_ids(int(getattr(user, "id")))
        return set(invited)
    return set()


def _library_item(row: VodMedia) -> dict[str, Any]:
    return {
        "id": row.id,
        "organization_id": row.organization_id,
        "folder_id": row.folder_id,
        "title": row.title,
        "status": row.status,
        "duration_ms": row.duration_ms,
    }


async def author_write_org(user: object) -> int:
    """School a new folder or unfiled upload belongs to."""
    if not can_edit_training_course(user):
        raise TrainingVodError("forbidden", http_status=403)
    raw = getattr(user, "organization_id", None)
    if raw is not None:
        return int(raw)
    org_ids = await author_org_scope(user)
    if org_ids is not None and len(org_ids) == 1:
        return next(iter(org_ids))
    raise TrainingVodError("organization_required", http_status=400)


def upload_context_matches(source_context: str, organization_id: int, user_id: int) -> bool:
    """True when the signature was issued for this school and author."""
    prefix = f"org:{int(organization_id)}:user:{int(user_id)}:media:"
    return source_context.startswith(prefix)


async def _folder_in_scope(db: AsyncSession, user: object, folder_id: str) -> VodFolder:
    if not can_edit_training_course(user):
        raise TrainingVodError("forbidden", http_status=403)
    org_ids = await author_org_scope(user)
    stmt = select(VodFolder).where(VodFolder.id == folder_id)
    if org_ids is not None:
        stmt = stmt.where(VodFolder.organization_id.in_(org_ids))
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise TrainingVodError("folder_not_found", http_status=404)
    return row


async def _upload_org(db: AsyncSession, user: object, folder_id: Optional[str]) -> int:
    if folder_id:
        folder = await _folder_in_scope(db, user, folder_id)
        return int(folder.organization_id)
    return await author_write_org(user)


async def create_author_folder(db: AsyncSession, user: object, name: str) -> VodFolder:
    """Add a folder in the author's school."""
    org_id = await author_write_org(user)
    try:
        return await create_folder(db, org_id, name)
    except VodCatalogError as exc:
        raise TrainingVodError(exc.code, http_status=exc.http_status) from exc


async def sign_author_upload(
    db: AsyncSession,
    user: object,
    folder_id: Optional[str],
) -> dict[str, Any]:
    """One-time upload signature for the open folder, or the author's school."""
    org_id = await _upload_org(db, user, folder_id)
    try:
        return issue_upload_signature(org_id, int(getattr(user, "id")), generate_vod_uuid())
    except VodCatalogError as exc:
        raise TrainingVodError(exc.code, http_status=exc.http_status) from exc


async def register_author_media(
    db: AsyncSession,
    user: User,
    file_id: str,
    title: str,
    folder_id: Optional[str],
    source_context: str,
) -> VodMedia:
    """Store a finished upload in the folder it was signed for."""
    org_id = await _upload_org(db, user, folder_id)
    if not upload_context_matches(source_context, org_id, int(user.id)):
        raise TrainingVodError("invalid_source", http_status=400)
    try:
        return await register_media(
            db,
            org_id,
            user,
            file_id,
            title,
            source_context=source_context,
            folder_id=folder_id,
        )
    except VodCatalogError as exc:
        raise TrainingVodError(exc.code, http_status=exc.http_status) from exc


async def _media_in_scope(db: AsyncSession, user: object, media_id: str) -> VodMedia:
    if not can_edit_training_course(user):
        raise TrainingVodError("forbidden", http_status=403)
    org_ids = await author_org_scope(user)
    stmt = select(VodMedia).where(VodMedia.id == media_id)
    if org_ids is not None:
        stmt = stmt.where(VodMedia.organization_id.in_(org_ids))
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise TrainingVodError("not_found", http_status=404)
    return row


async def rename_author_folder(db: AsyncSession, user: object, folder_id: str, name: str) -> VodFolder:
    """Rename a folder the author can already see."""
    row = await _folder_in_scope(db, user, folder_id)
    try:
        return await rename_folder(db, row, name)
    except VodCatalogError as exc:
        raise TrainingVodError(exc.code, http_status=exc.http_status) from exc


async def delete_author_folder(db: AsyncSession, user: object, folder_id: str) -> None:
    """Remove a folder. Its videos become unfiled."""
    row = await _folder_in_scope(db, user, folder_id)
    await delete_folder(db, row)


async def rename_author_media(db: AsyncSession, user: object, media_id: str, title: str) -> VodMedia:
    """Rename a video the author can already see."""
    row = await _media_in_scope(db, user, media_id)
    try:
        return await rename_media(db, row, title)
    except VodCatalogError as exc:
        raise TrainingVodError(exc.code, http_status=exc.http_status) from exc


async def delete_author_media(db: AsyncSession, user: object, media_id: str) -> None:
    """Drop a video from the library and from Tencent when the call succeeds."""
    row = await _media_in_scope(db, user, media_id)
    try:
        await delete_catalog_media(db, row)
    except VodCatalogError as exc:
        raise TrainingVodError(exc.code, http_status=exc.http_status) from exc


async def list_author_library(db: AsyncSession, user: object) -> dict[str, Any]:
    """Folders and videos the course author may browse, including ones still processing."""
    if not can_edit_training_course(user):
        raise TrainingVodError("forbidden", http_status=403)
    org_ids = await author_org_scope(user)
    if org_ids is not None and not org_ids:
        return {"folders": [], "items": []}
    folder_stmt = select(VodFolder).order_by(VodFolder.name.asc())
    media_stmt = select(VodMedia).order_by(VodMedia.title.asc()).limit(LIBRARY_LIMIT)
    if org_ids is not None:
        folder_stmt = folder_stmt.where(VodFolder.organization_id.in_(org_ids))
        media_stmt = media_stmt.where(VodMedia.organization_id.in_(org_ids))
    folders = list((await db.execute(folder_stmt)).scalars().all())
    items = list((await db.execute(media_stmt)).scalars().all())
    return {
        "folders": [serialize_folder(row) for row in folders],
        "items": [_library_item(row) for row in items],
    }


async def _class_course_plays(db: AsyncSession, user: object, media_id: str) -> bool:
    """The live class in the user's school is showing a published course with this video."""
    org_id = getattr(user, "organization_id", None)
    if org_id is None:
        return False
    session = await get_session(int(org_id))
    if session is None or not is_active_session(session):
        return False
    course_id = str(session.get("course_id") or "")
    if not course_id:
        return False
    found = await db.scalar(
        select(TrainingCourse.id).where(TrainingCourse.id == course_id, published_media(media_id)).limit(1)
    )
    return found is not None


async def play_for_training(db: AsyncSession, user: object, media_id: str) -> dict[str, Any]:
    """Play token for an author in scope, a video in the school's live class, or a learner course."""
    try:
        row = await get_media(db, media_id, None)
    except VodCatalogError as exc:
        raise TrainingVodError(exc.code, http_status=exc.http_status) from exc
    if can_lead_any_training(user):
        org_ids = await author_org_scope(user)
        if org_ids is None or int(row.organization_id) in org_ids:
            return issue_play_token(row)
    if await _class_course_plays(db, user, media_id) or await learner_course_plays(db, media_id):
        if row.status != VOD_STATUS_READY:
            raise TrainingVodError("not_ready", http_status=409)
        return issue_play_token(row)
    raise TrainingVodError("forbidden", http_status=403)
