"""Chrome extension: clip a page diagram into the user's library.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from services.knowledge.extension_diagram_import import (
    MAX_CAPTURE_IMAGE_BYTES,
    CapturedDiagramImportError,
    CapturedDiagramRequest,
    import_captured_diagram,
    normalize_capture_image_mime,
)
from services.learning_space.ai_gate import assert_student_ai_capability
from utils.auth import get_current_user

router = APIRouter(tags=["extension"])

_STATUS_FOR_CODE = {
    "empty_image": 400,
    "unsupported_image": 400,
    "not_a_diagram": 422,
    "content_too_long": 413,
    "vision_unauthorized": 502,
    "vision_failed": 502,
    "library_full": 409,
    "save_failed": 503,
}


def _request_id(request: Request) -> Optional[str]:
    """Keep the client correlation id short enough for logs."""
    raw = (request.headers.get("x-request-id") or "").strip()
    if not raw:
        return None
    return raw[:128]


@router.post("/extension/import_captured_diagram")
async def extension_import_captured_diagram(
    request: Request,
    file: UploadFile = File(...),
    language: str = Form("zh"),
    page_title: str = Form(""),
    page_url: str = Form(""),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> dict[str, object]:
    """Vision-import a clipped diagram image into a new library diagram."""
    await assert_student_ai_capability(db, current_user, request, "file_generate")
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "extension_import_captured_diagram",
        identifier,
        max_requests=20,
        window_seconds=60,
    )
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty_image")
    if len(raw) > MAX_CAPTURE_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="image_too_large")
    mime = normalize_capture_image_mime(file.content_type or "", file.filename or "")
    if not mime:
        raise HTTPException(status_code=400, detail="unsupported_image")

    org_id = getattr(current_user, "organization_id", None)
    captured = CapturedDiagramRequest(
        user_id=int(current_user.id),
        organization_id=int(org_id) if org_id is not None else None,
        image_bytes=raw,
        mime_type=mime,
        language=language,
        page_title=(page_title or "").strip()[:200],
        page_url=(page_url or "").strip()[:2000],
        http_request_id=_request_id(request),
    )
    try:
        return await import_captured_diagram(captured)
    except CapturedDiagramImportError as exc:
        status = _STATUS_FOR_CODE.get(exc.code, 500)
        raise HTTPException(status_code=status, detail=exc.code) from exc
