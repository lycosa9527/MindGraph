"""My library AI course-resource API."""

from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.library_course_resources import LibraryCourseResource, generate_course_resource_uuid
from models.responses import LibraryCourseResourceItem, LibraryCourseResourceListResponse
from services.library.course_resource_pack import (
    MAX_COURSE_RESOURCES_PER_USER,
    MAX_COURSE_ZIP_BYTES,
    CoursePackError,
    sanitize_course_filename,
    sanitize_course_title,
    unpack_course_upload,
)
from services.library.course_resource_share_access import course_viewer_counts
from services.library.course_resource_storage import (
    delete_course_site,
    logical_prefix_for,
    replace_course_site,
    store_course_site,
)
from services.utils.typing_helpers import result_rowcount
from utils.auth import get_current_user
from utils.db.session_open import user_rls_session

from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

logger = logging.getLogger(__name__)

router = APIRouter(tags=["library-course-resources"])


class CourseResourceRenameRequest(BaseModel):
    """Rename a saved course resource."""

    title: str = Field(..., min_length=1, max_length=200)


class CourseResourceShareRequest(BaseModel):
    """Expiry and unique-viewer cap for a course share link."""

    share_expires_at: datetime | None = None
    share_max_viewers: int | None = Field(None, ge=1, le=10000)


def _item(row: LibraryCourseResource, viewer_count: int = 0) -> LibraryCourseResourceItem:
    return LibraryCourseResourceItem(
        id=row.id,
        title=row.title,
        filename=row.filename,
        byte_size=row.byte_size,
        share_token=row.share_token,
        share_path=f"/c/{row.share_token}",
        share_expires_at=row.share_expires_at,
        share_max_viewers=row.share_max_viewers,
        share_viewer_count=viewer_count,
        created_at=row.created_at or datetime.now(UTC),
        updated_at=row.updated_at or datetime.now(UTC),
    )


async def _item_for(row: LibraryCourseResource) -> LibraryCourseResourceItem:
    counts = await course_viewer_counts([row.id])
    return _item(row, counts.get(row.id, 0))


def _new_share_token() -> str:
    return secrets.token_urlsafe(24)


async def _cleanup_saved_site(prefix: str) -> None:
    """Drop files left behind when a save does not commit."""
    try:
        await delete_course_site(prefix)
    except (RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] save cleanup failed prefix=%s: %s", prefix, exc)


async def _commit_new_course(db: AsyncSession, row: LibraryCourseResource) -> None:
    """Insert a course row, retrying once when the share token collides."""
    db.add(row)
    try:
        await db.commit()
        return
    except IntegrityError:
        await db.rollback()
    row.share_token = _new_share_token()
    db.add(row)
    await db.commit()


async def _read_upload(file: UploadFile) -> tuple[bytes, str]:
    payload = await file.read(MAX_COURSE_ZIP_BYTES + 1)
    if len(payload) > MAX_COURSE_ZIP_BYTES:
        raise HTTPException(status_code=413, detail="Course file is too large")
    if not payload:
        raise HTTPException(status_code=400, detail="Course file is empty")
    filename = sanitize_course_filename(file.filename or "")
    return payload, filename


def _unpack_or_400(payload: bytes, filename: str) -> dict[str, bytes]:
    try:
        return unpack_course_upload(payload, filename)
    except CoursePackError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/library-course-resources", response_model=LibraryCourseResourceListResponse)
async def list_library_course_resources(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> LibraryCourseResourceListResponse:
    """List the current user's saved course resources."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_course_resources",
        identifier,
        max_requests=100,
        window_seconds=60,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            result = await db.execute(
                select(LibraryCourseResource)
                .where(LibraryCourseResource.user_id == current_user.id)
                .order_by(LibraryCourseResource.updated_at.desc())
            )
            rows = list(result.scalars().all())
    except SQLAlchemyError as exc:
        logger.error("[CourseResource] list failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to list course resources") from exc
    counts = await course_viewer_counts([row.id for row in rows])
    return LibraryCourseResourceListResponse(items=[_item(row, counts.get(row.id, 0)) for row in rows])


@router.post("/library-course-resources", response_model=LibraryCourseResourceItem)
async def save_library_course_resource(
    request: Request,
    current_user: User = Depends(get_current_user),
    file: UploadFile = File(...),
    title: str = Form(""),
) -> LibraryCourseResourceItem:
    """Save a WorkBuddy zip or HTML file into My library."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_course_resources",
        identifier,
        max_requests=20,
        window_seconds=60,
    )
    payload, filename = await _read_upload(file)
    files = _unpack_or_400(payload, filename)
    resource_id = generate_course_resource_uuid()
    prefix = logical_prefix_for(current_user.id, resource_id)
    now = datetime.now(UTC)
    row = LibraryCourseResource(
        id=resource_id,
        user_id=current_user.id,
        organization_id=getattr(current_user, "organization_id", None),
        title=sanitize_course_title(title, filename),
        filename=filename,
        byte_size=sum(len(data) for data in files.values()),
        cos_prefix=prefix,
        share_token=_new_share_token(),
        share_expires_at=now + timedelta(days=1),
        entry_path="index.html",
        created_at=now,
        updated_at=now,
    )
    stored = False
    try:
        async with user_rls_session(current_user.id) as db:
            locked = await db.execute(
                select(LibraryCourseResource.id)
                .where(LibraryCourseResource.user_id == current_user.id)
                .with_for_update()
            )
            if len(list(locked.scalars().all())) >= MAX_COURSE_RESOURCES_PER_USER:
                raise HTTPException(status_code=400, detail="Course resource library is full")
            stored = True
            await store_course_site(prefix, files)
            await _commit_new_course(db, row)
            stored = False
            await db.refresh(row)
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] save failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to save course resource") from exc
    finally:
        if stored:
            await _cleanup_saved_site(prefix)
    return _item(row, 0)


@router.patch("/library-course-resources/{resource_id}", response_model=LibraryCourseResourceItem)
async def rename_library_course_resource(
    resource_id: str,
    body: CourseResourceRenameRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> LibraryCourseResourceItem:
    """Rename a saved course resource."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_course_resources",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            row = await db.scalar(
                select(LibraryCourseResource).where(
                    LibraryCourseResource.id == resource_id,
                    LibraryCourseResource.user_id == current_user.id,
                )
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Course resource not found")
            row.title = sanitize_course_title(body.title, row.filename)
            row.updated_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(row)
    except SQLAlchemyError as exc:
        logger.error("[CourseResource] rename failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to rename course resource") from exc
    return await _item_for(row)


@router.patch(
    "/library-course-resources/{resource_id}/share",
    response_model=LibraryCourseResourceItem,
)
async def update_library_course_resource_share(
    resource_id: str,
    body: CourseResourceShareRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> LibraryCourseResourceItem:
    """Set expiry and unique-viewer cap for a course share link."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_course_resources",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    expires_at = body.share_expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    try:
        async with user_rls_session(current_user.id) as db:
            row = await db.scalar(
                select(LibraryCourseResource).where(
                    LibraryCourseResource.id == resource_id,
                    LibraryCourseResource.user_id == current_user.id,
                )
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Course resource not found")
            row.share_expires_at = expires_at
            row.share_max_viewers = body.share_max_viewers
            row.updated_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(row)
    except SQLAlchemyError as exc:
        logger.error("[CourseResource] share update failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to update course share link") from exc
    return await _item_for(row)


@router.post(
    "/library-course-resources/{resource_id}/replace",
    response_model=LibraryCourseResourceItem,
)
async def replace_library_course_resource(
    resource_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    file: UploadFile = File(...),
) -> LibraryCourseResourceItem:
    """Replace the files of a saved course resource."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_course_resources",
        identifier,
        max_requests=20,
        window_seconds=60,
    )
    payload, filename = await _read_upload(file)
    files = _unpack_or_400(payload, filename)
    try:
        async with user_rls_session(current_user.id) as db:
            row = await db.scalar(
                select(LibraryCourseResource).where(
                    LibraryCourseResource.id == resource_id,
                    LibraryCourseResource.user_id == current_user.id,
                )
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Course resource not found")
            await replace_course_site(row.cos_prefix, files)
            row.filename = filename
            row.byte_size = sum(len(data) for data in files.values())
            row.updated_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(row)
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] replace failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to replace course resource") from exc
    return await _item_for(row)


@router.delete("/library-course-resources/{resource_id}")
async def delete_library_course_resource(
    resource_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, bool]:
    """Delete a saved course resource."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_course_resources",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    prefix = ""
    try:
        async with user_rls_session(current_user.id) as db:
            row = await db.scalar(
                select(LibraryCourseResource).where(
                    LibraryCourseResource.id == resource_id,
                    LibraryCourseResource.user_id == current_user.id,
                )
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Course resource not found")
            prefix = row.cos_prefix
            result = await db.execute(
                delete(LibraryCourseResource).where(
                    LibraryCourseResource.id == resource_id,
                    LibraryCourseResource.user_id == current_user.id,
                )
            )
            if result_rowcount(result) == 0:
                raise HTTPException(status_code=404, detail="Course resource not found")
            await db.commit()
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] delete failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to delete course resource") from exc
    try:
        await delete_course_site(prefix)
    except (RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] leftover files after delete prefix=%s: %s", prefix, exc)
    return {"ok": True}
