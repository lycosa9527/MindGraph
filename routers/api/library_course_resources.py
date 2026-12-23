"""My library AI course-resource API."""

from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError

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
from services.library.course_resource_storage import (
    delete_course_site,
    logical_prefix_for,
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


def _item(row: LibraryCourseResource) -> LibraryCourseResourceItem:
    return LibraryCourseResourceItem(
        id=row.id,
        title=row.title,
        filename=row.filename,
        byte_size=row.byte_size,
        share_token=row.share_token,
        share_path=f"/c/{row.share_token}",
        created_at=row.created_at or datetime.now(UTC),
        updated_at=row.updated_at or datetime.now(UTC),
    )


def _new_share_token() -> str:
    return secrets.token_urlsafe(24)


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
    return LibraryCourseResourceListResponse(items=[_item(row) for row in rows])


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
        entry_path="index.html",
        created_at=now,
        updated_at=now,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            count = await db.scalar(
                select(func.count())
                .select_from(LibraryCourseResource)
                .where(LibraryCourseResource.user_id == current_user.id)
            )
            if int(count or 0) >= MAX_COURSE_RESOURCES_PER_USER:
                raise HTTPException(status_code=400, detail="Course resource library is full")
            await store_course_site(prefix, files)
            db.add(row)
            await db.commit()
            await db.refresh(row)
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] save failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to save course resource") from exc
    return _item(row)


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
    return _item(row)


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
            await delete_course_site(row.cos_prefix)
            await store_course_site(row.cos_prefix, files)
            row.filename = filename
            row.byte_size = sum(len(data) for data in files.values())
            row.updated_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(row)
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] replace failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to replace course resource") from exc
    return _item(row)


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
        await delete_course_site(prefix)
    except (SQLAlchemyError, RuntimeError, ValueError, OSError) as exc:
        logger.error("[CourseResource] delete failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to delete course resource") from exc
    return {"ok": True}
