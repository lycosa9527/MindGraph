"""My library teaching-design file API."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import defer

from models.domain.auth import User
from models.domain.library_teaching_designs import (
    TEACHING_DESIGN_FORMAT_DOCX,
    LibraryTeachingDesign,
    generate_teaching_design_uuid,
)
from models.responses import LibraryTeachingDesignItem, LibraryTeachingDesignListResponse
from services.mindmate.library_teaching_design import (
    MAX_TEACHING_DESIGN_BYTES,
    MAX_TEACHING_DESIGNS_PER_USER,
    TEACHING_DESIGN_MIME,
    is_teaching_design_docx,
    sanitize_teaching_design_filename,
    sanitize_teaching_design_source_id,
    sanitize_teaching_design_title,
    teaching_design_content_disposition,
)
from services.mindmate.teaching_design_export_build import (
    TeachingDesignBuildError,
    build_teaching_design_docx,
)
from services.utils.typing_helpers import result_rowcount
from utils.auth import get_current_user
from utils.db.session_open import user_rls_session

from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

logger = logging.getLogger(__name__)

router = APIRouter(tags=["library-teaching-designs"])


class LibraryTeachingDesignArchiveBody(BaseModel):
    """JSON body for archiving a flagged teaching-design reply."""

    assistant_markdown: str = Field(..., min_length=1)
    reply_kind: str | None = None
    user_prompt: str | None = None
    conversation_id: str | None = None
    message_id: str | None = None


class LibraryTeachingDesignRename(BaseModel):
    """JSON body for renaming a saved teaching design."""

    title: str = Field(..., min_length=1, max_length=200)


def _design_item(row: LibraryTeachingDesign) -> LibraryTeachingDesignItem:
    return LibraryTeachingDesignItem(
        id=row.id,
        title=row.title,
        filename=row.filename,
        file_format=row.file_format,
        byte_size=row.byte_size,
        conversation_id=row.conversation_id,
        message_id=row.message_id,
        created_at=row.created_at or datetime.now(UTC),
        updated_at=row.updated_at or datetime.now(UTC),
    )


def _http_from_build(error: TeachingDesignBuildError) -> HTTPException:
    if error.detail == "teaching_design_too_large":
        return HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=error.detail)
    if error.detail == "teaching_design_build_failed":
        return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=error.detail)
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error.detail)


async def _load_owned(user_id: int, design_id: str) -> LibraryTeachingDesign | None:
    async with user_rls_session(user_id) as db:
        return await db.scalar(
            select(LibraryTeachingDesign).where(
                LibraryTeachingDesign.id == design_id,
                LibraryTeachingDesign.user_id == user_id,
            )
        )


@router.get("/library-teaching-designs", response_model=LibraryTeachingDesignListResponse)
async def list_library_teaching_designs(
    request: Request,
    current_user=Depends(get_current_user),
) -> LibraryTeachingDesignListResponse:
    """List the current user's archived teaching-design files."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_teaching_designs",
        identifier,
        max_requests=100,
        window_seconds=60,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            result = await db.execute(
                select(LibraryTeachingDesign)
                .options(defer(LibraryTeachingDesign.content))
                .where(LibraryTeachingDesign.user_id == current_user.id)
                .order_by(LibraryTeachingDesign.updated_at.desc())
            )
            rows = list(result.scalars().all())
    except SQLAlchemyError as exc:
        logger.error("[LibraryTeachingDesigns] list failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to list teaching designs") from exc
    return LibraryTeachingDesignListResponse(designs=[_design_item(row) for row in rows])


@router.post("/library-teaching-designs", response_model=LibraryTeachingDesignItem)
async def archive_library_teaching_design(
    body: LibraryTeachingDesignArchiveBody,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> LibraryTeachingDesignItem:
    """Turn a flagged MindMate teaching-design reply into a library Word file."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_teaching_designs",
        identifier,
        max_requests=20,
        window_seconds=60,
    )
    try:
        docx_bytes, filename = await build_teaching_design_docx(
            current_user,
            body.assistant_markdown,
            body.reply_kind,
            body.user_prompt,
        )
    except TeachingDesignBuildError as exc:
        raise _http_from_build(exc) from exc
    if not docx_bytes or not is_teaching_design_docx(docx_bytes):
        raise HTTPException(status_code=400, detail="teaching_design_build_failed")
    if len(docx_bytes) > MAX_TEACHING_DESIGN_BYTES:
        raise HTTPException(status_code=413, detail="teaching_design_too_large")
    filename = sanitize_teaching_design_filename(filename)
    title = sanitize_teaching_design_title("", filename)
    message_id = sanitize_teaching_design_source_id(body.message_id)
    conversation_id = sanitize_teaching_design_source_id(body.conversation_id)
    now = datetime.now(UTC)
    try:
        async with user_rls_session(current_user.id) as db:
            existing = None
            if message_id:
                existing = await db.scalar(
                    select(LibraryTeachingDesign).where(
                        LibraryTeachingDesign.user_id == current_user.id,
                        LibraryTeachingDesign.message_id == message_id,
                    )
                )
            if existing is not None:
                existing.title = title
                existing.filename = filename
                existing.file_format = TEACHING_DESIGN_FORMAT_DOCX
                existing.mime_type = TEACHING_DESIGN_MIME
                existing.byte_size = len(docx_bytes)
                existing.content = docx_bytes
                existing.conversation_id = conversation_id
                existing.updated_at = now
                await db.commit()
                await db.refresh(existing)
                return _design_item(existing)
            count = await db.scalar(
                select(func.count())
                .select_from(LibraryTeachingDesign)
                .where(LibraryTeachingDesign.user_id == current_user.id)
            )
            if int(count or 0) >= MAX_TEACHING_DESIGNS_PER_USER:
                raise HTTPException(status_code=400, detail="Teaching design library is full")
            row = LibraryTeachingDesign(
                id=generate_teaching_design_uuid(),
                user_id=current_user.id,
                title=title,
                filename=filename,
                file_format=TEACHING_DESIGN_FORMAT_DOCX,
                mime_type=TEACHING_DESIGN_MIME,
                byte_size=len(docx_bytes),
                content=docx_bytes,
                conversation_id=conversation_id,
                message_id=message_id,
                created_at=now,
                updated_at=now,
            )
            db.add(row)
            await db.commit()
            await db.refresh(row)
            return _design_item(row)
    except SQLAlchemyError as exc:
        logger.error("[LibraryTeachingDesigns] archive failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to archive teaching design") from exc


@router.get("/library-teaching-designs/{design_id}/file")
async def download_library_teaching_design(
    design_id: str,
    request: Request,
    current_user=Depends(get_current_user),
) -> Response:
    """Download a saved teaching-design file."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_teaching_designs",
        identifier,
        max_requests=60,
        window_seconds=60,
    )
    try:
        row = await _load_owned(current_user.id, design_id)
    except SQLAlchemyError as exc:
        logger.error("[LibraryTeachingDesigns] download failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to download teaching design") from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Teaching design not found")
    return Response(
        content=row.content,
        media_type=row.mime_type,
        headers={"Content-Disposition": teaching_design_content_disposition(row.filename)},
    )


@router.patch("/library-teaching-designs/{design_id}", response_model=LibraryTeachingDesignItem)
async def rename_library_teaching_design(
    design_id: str,
    payload: LibraryTeachingDesignRename,
    request: Request,
    current_user=Depends(get_current_user),
) -> LibraryTeachingDesignItem:
    """Rename a saved teaching design."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_teaching_designs",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    title = sanitize_teaching_design_title(payload.title, "teaching-design.docx")
    try:
        async with user_rls_session(current_user.id) as db:
            row = await db.scalar(
                select(LibraryTeachingDesign).where(
                    LibraryTeachingDesign.id == design_id,
                    LibraryTeachingDesign.user_id == current_user.id,
                )
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Teaching design not found")
            row.title = title
            row.updated_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(row)
            return _design_item(row)
    except SQLAlchemyError as exc:
        logger.error("[LibraryTeachingDesigns] rename failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to rename teaching design") from exc


@router.delete("/library-teaching-designs/{design_id}")
async def delete_library_teaching_design(
    design_id: str,
    request: Request,
    current_user=Depends(get_current_user),
) -> dict[str, bool]:
    """Delete a saved teaching-design file."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_teaching_designs",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            result = await db.execute(
                delete(LibraryTeachingDesign).where(
                    LibraryTeachingDesign.id == design_id,
                    LibraryTeachingDesign.user_id == current_user.id,
                )
            )
            if result_rowcount(result) == 0:
                raise HTTPException(status_code=404, detail="Teaching design not found")
            await db.commit()
    except SQLAlchemyError as exc:
        logger.error("[LibraryTeachingDesigns] delete failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to delete teaching design") from exc
    return {"ok": True}
