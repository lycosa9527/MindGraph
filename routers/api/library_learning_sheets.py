"""My library learning-sheet file API."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import defer

from models.domain.diagrams import Diagram
from models.domain.library_learning_sheets import LibraryLearningSheet, generate_learning_sheet_uuid
from models.responses import LibraryLearningSheetItem, LibraryLearningSheetListResponse
from services.diagram.library_learning_sheet import (
    MAX_LEARNING_SHEETS_PER_USER,
    MAX_LEARNING_SHEET_BYTES,
    detect_learning_sheet_format,
    learning_sheet_content_disposition,
    mime_type_for_format,
    sanitize_learning_sheet_filename,
    sanitize_learning_sheet_title,
)
from utils.auth import get_current_user
from utils.db.session_open import user_rls_session

from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

logger = logging.getLogger(__name__)

router = APIRouter(tags=["library-learning-sheets"])


def _sheet_item(row: LibraryLearningSheet) -> LibraryLearningSheetItem:
    return LibraryLearningSheetItem(
        id=row.id,
        title=row.title,
        filename=row.filename,
        file_format=row.file_format,
        byte_size=row.byte_size,
        diagram_id=row.diagram_id,
        created_at=row.created_at or datetime.now(UTC),
        updated_at=row.updated_at or datetime.now(UTC),
    )


async def _owned_diagram_id(user_id: int, diagram_id: str | None) -> str | None:
    cleaned = (diagram_id or "").strip()
    if not cleaned:
        return None
    async with user_rls_session(user_id) as db:
        found = await db.scalar(
            select(Diagram.id).where(
                Diagram.id == cleaned,
                Diagram.user_id == user_id,
                ~Diagram.is_deleted,
            )
        )
    if found is None:
        raise HTTPException(status_code=400, detail="Unknown diagram")
    return cleaned


@router.get("/library-learning-sheets", response_model=LibraryLearningSheetListResponse)
async def list_library_learning_sheets(
    request: Request,
    current_user=Depends(get_current_user),
) -> LibraryLearningSheetListResponse:
    """List the current user's saved learning-sheet files."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_learning_sheets",
        identifier,
        max_requests=100,
        window_seconds=60,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            result = await db.execute(
                select(LibraryLearningSheet)
                .options(defer(LibraryLearningSheet.content))
                .where(LibraryLearningSheet.user_id == current_user.id)
                .order_by(LibraryLearningSheet.updated_at.desc())
            )
            rows = list(result.scalars().all())
    except SQLAlchemyError as exc:
        logger.error("[LibraryLearningSheets] list failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to list learning sheets") from exc
    return LibraryLearningSheetListResponse(sheets=[_sheet_item(row) for row in rows])


@router.post("/library-learning-sheets", response_model=LibraryLearningSheetItem)
async def save_library_learning_sheet(
    request: Request,
    current_user=Depends(get_current_user),
    file: UploadFile = File(...),
    title: str = Form(""),
    diagram_id: str = Form(""),
) -> LibraryLearningSheetItem:
    """Save a learning-sheet PDF or DOCX into My library."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_learning_sheets",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    payload = await file.read(MAX_LEARNING_SHEET_BYTES + 1)
    if len(payload) > MAX_LEARNING_SHEET_BYTES:
        raise HTTPException(status_code=413, detail="Learning sheet file is too large")
    if not payload:
        raise HTTPException(status_code=400, detail="Learning sheet file is empty")
    filename = sanitize_learning_sheet_filename(file.filename or "", "pdf")
    file_format = detect_learning_sheet_format(payload, file.filename or "")
    if file_format is None:
        raise HTTPException(status_code=400, detail="Learning sheet must be a PDF or DOCX file")
    filename = sanitize_learning_sheet_filename(file.filename or filename, file_format)
    owned_diagram_id = await _owned_diagram_id(current_user.id, diagram_id)
    now = datetime.now(UTC)
    row = LibraryLearningSheet(
        id=generate_learning_sheet_uuid(),
        user_id=current_user.id,
        diagram_id=owned_diagram_id,
        title=sanitize_learning_sheet_title(title, filename),
        filename=filename,
        file_format=file_format,
        mime_type=mime_type_for_format(file_format),
        byte_size=len(payload),
        content=payload,
        created_at=now,
        updated_at=now,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            count = await db.scalar(
                select(func.count())
                .select_from(LibraryLearningSheet)
                .where(LibraryLearningSheet.user_id == current_user.id)
            )
            if int(count or 0) >= MAX_LEARNING_SHEETS_PER_USER:
                raise HTTPException(status_code=400, detail="Learning sheet library is full")
            db.add(row)
            await db.commit()
            await db.refresh(row)
    except SQLAlchemyError as exc:
        logger.error("[LibraryLearningSheets] save failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to save learning sheet") from exc
    return _sheet_item(row)


@router.get("/library-learning-sheets/{sheet_id}/file")
async def download_library_learning_sheet(
    sheet_id: str,
    request: Request,
    current_user=Depends(get_current_user),
) -> Response:
    """Download a saved learning-sheet file."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_learning_sheets",
        identifier,
        max_requests=60,
        window_seconds=60,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            row = await db.scalar(
                select(LibraryLearningSheet).where(
                    LibraryLearningSheet.id == sheet_id,
                    LibraryLearningSheet.user_id == current_user.id,
                )
            )
    except SQLAlchemyError as exc:
        logger.error("[LibraryLearningSheets] download failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to download learning sheet") from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Learning sheet not found")
    return Response(
        content=row.content,
        media_type=row.mime_type,
        headers={"Content-Disposition": learning_sheet_content_disposition(row.filename)},
    )


@router.delete("/library-learning-sheets/{sheet_id}")
async def delete_library_learning_sheet(
    sheet_id: str,
    request: Request,
    current_user=Depends(get_current_user),
) -> dict[str, bool]:
    """Delete a saved learning-sheet file."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "library_learning_sheets",
        identifier,
        max_requests=40,
        window_seconds=60,
    )
    try:
        async with user_rls_session(current_user.id) as db:
            row = await db.scalar(
                select(LibraryLearningSheet).where(
                    LibraryLearningSheet.id == sheet_id,
                    LibraryLearningSheet.user_id == current_user.id,
                )
            )
            if row is None:
                raise HTTPException(status_code=404, detail="Learning sheet not found")
            await db.delete(row)
            await db.commit()
    except SQLAlchemyError as exc:
        logger.error("[LibraryLearningSheets] delete failed user=%s: %s", current_user.id, exc)
        raise HTTPException(status_code=500, detail="Failed to delete learning sheet") from exc
    return {"ok": True}
