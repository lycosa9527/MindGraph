"""My library AI course-resource API."""

from __future__ import annotations

import asyncio
import logging
import secrets
from collections.abc import Coroutine
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from anyio import CancelScope
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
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
from utils.auth import get_current_user
from utils.auth.roles import is_student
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


async def _finish_write[T](operation: Coroutine[Any, Any, T]) -> T:
    """Resolve the storage/commit outcome before propagating request cancellation."""
    finished: list[T] = []
    with CancelScope(shield=True):
        task = asyncio.create_task(operation)
        try:
            finished.append(await asyncio.shield(task))
        except asyncio.CancelledError:
            finished.append(await task)
            raise
    return finished[0]


async def _check_capacity(db: AsyncSession, user_id: int) -> None:
    count = await db.scalar(
        select(func.count(LibraryCourseResource.id)).where(LibraryCourseResource.user_id == user_id)
    )
    if count is not None and count >= MAX_COURSE_RESOURCES_PER_USER:
        raise HTTPException(status_code=400, detail="Course resource library is full")


async def _commit_new_course(db: AsyncSession, row: LibraryCourseResource) -> None:
    """Insert a course row, retrying once when the share token collides."""
    for attempt in range(2):
        # Lock the owner, not the current set of rows: concurrent inserts can
        # otherwise both see the last free slot, even after SELECT FOR UPDATE.
        key = func.hashtextextended(f"library-course-resources/{row.user_id}", 0)
        await db.scalar(select(func.pg_advisory_xact_lock(key)))
        await _check_capacity(db, row.user_id)
        db.add(row)
        try:
            await db.commit()
            return
        except IntegrityError:
            await db.rollback()
            if attempt:
                raise
            row.share_token = _new_share_token()


async def _publish_stored_course(request: Request, row: LibraryCourseResource) -> None:
    """The storage layer cleans partial writes; we own a fully staged site."""
    prefix = row.cos_prefix
    committed = False
    try:
        if await request.is_disconnected():
            raise HTTPException(status_code=499, detail="Client disconnected")
        async with user_rls_session(row.user_id) as db:
            await _commit_new_course(db, row)
            committed = True
    finally:
        if not committed:
            try:
                await delete_course_site(prefix)
            except (RuntimeError, ValueError, OSError) as exc:
                logger.error("[CourseResource] save cleanup failed prefix=%s: %s", prefix, exc)


async def _read_upload(
    request: Request, current_user: User, file: UploadFile, *, workspace: bool = False
) -> tuple[dict[str, bytes], str]:
    """Release the multipart spool before unpacking or waiting on DB/COS."""
    try:
        if workspace and is_student(current_user):
            raise HTTPException(status_code=403, detail="Student access denied")
        await check_endpoint_rate_limit(
            "library_course_resources",
            get_rate_limit_identifier(current_user, request),
            max_requests=20,
            window_seconds=60,
        )
        if file.size is not None and file.size > MAX_COURSE_ZIP_BYTES:
            raise HTTPException(status_code=413, detail="Course file is too large")
        payload = await file.read(MAX_COURSE_ZIP_BYTES + 1)
    finally:
        with CancelScope(shield=True):
            await file.close()
    if len(payload) > MAX_COURSE_ZIP_BYTES:
        raise HTTPException(status_code=413, detail="Course file is too large")
    if not payload:
        raise HTTPException(status_code=400, detail="Course file is empty")
    filename = sanitize_course_filename(file.filename or "")
    try:
        return await asyncio.to_thread(unpack_course_upload, payload, filename), filename
    except CoursePackError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/my-library/course-resources", response_model=LibraryCourseResourceListResponse)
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


@router.post("/my-library/course-resources", response_model=LibraryCourseResourceItem)
async def save_library_course_resource(
    request: Request,
    current_user: User = Depends(get_current_user),
    file: UploadFile = File(...),
    title: Annotated[str, Form()] = "",
    workspace: Annotated[bool, Form()] = False,
) -> LibraryCourseResourceItem:
    """Publish a workspace handout or save a legacy zip or HTML upload."""
    files, filename = await _read_upload(request, current_user, file, workspace=workspace)
    resource_id = generate_course_resource_uuid()
    prefix = logical_prefix_for(current_user.id, resource_id, workspace=workspace)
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
    try:
        # Avoid holding a connection or row locks through a multi-file upload.
        async with user_rls_session(current_user.id) as db:
            await _check_capacity(db, current_user.id)
        await store_course_site(prefix, files)
        await _finish_write(_publish_stored_course(request, row))
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] save failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to save course resource") from exc
    return _item(row, 0)


@router.patch("/my-library/course-resources/{resource_id}", response_model=LibraryCourseResourceItem)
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
    "/my-library/course-resources/{resource_id}/share",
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


async def _change_course_site(
    user_id: int, resource_id: str, replacement: tuple[dict[str, bytes], str] | None
) -> LibraryCourseResource:
    """Serialize replace/delete and keep the owner row retryable on storage failure."""
    async with user_rls_session(user_id) as db, db.begin():
        row = await db.scalar(
            select(LibraryCourseResource)
            .where(LibraryCourseResource.id == resource_id, LibraryCourseResource.user_id == user_id)
            .with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Course resource not found")
        if replacement is None:
            await db.delete(row)
            await db.flush()
            await delete_course_site(row.cos_prefix)
        else:
            files, row.filename = replacement
            row.byte_size = sum(len(data) for data in files.values())
            row.updated_at = datetime.now(UTC)
            await db.flush()
            await replace_course_site(row.cos_prefix, files)
        return row


@router.post(
    "/my-library/course-resources/{resource_id}/replace",
    response_model=LibraryCourseResourceItem,
)
async def replace_library_course_resource(
    resource_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    file: UploadFile = File(...),
) -> LibraryCourseResourceItem:
    """Replace the files of a saved course resource."""
    replacement = await _read_upload(request, current_user, file)
    try:
        row = await _finish_write(_change_course_site(current_user.id, resource_id, replacement))
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] replace failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to replace course resource") from exc
    return await _item_for(row)


@router.delete("/my-library/course-resources/{resource_id}")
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
    try:
        await _finish_write(_change_course_site(current_user.id, resource_id, None))
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] delete failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to delete course resource") from exc
    return {"ok": True}
