"""HTTP handler: Kitty conversation image → OCR / hand-drawn rebuild."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import File, Form, HTTPException, UploadFile

from models.domain.auth import User
from services.knowledge.conversation_diagram_pdf import (
    PDF_CONTENT_TYPE,
    rasterize_pdf_first_page_png,
)
from services.knowledge.conversation_image import process_conversation_image
from services.knowledge.conversation_image_upload import (
    ALLOWED_CONVERSATION_DIAGRAM_TYPES,
    ALLOWED_CONVERSATION_IMAGE_TYPES,
    normalize_conversation_image_content_type,
    validate_conversation_image_bytes,
)
from services.monitoring.module_activity import schedule_module_activity
from services.utils.error_types import FILE_IO_ERRORS, LLM_PIPELINE_ERRORS

logger = logging.getLogger(__name__)

_PROCESS_ERRORS: tuple[type[BaseException], ...] = LLM_PIPELINE_ERRORS + FILE_IO_ERRORS


async def kitty_rest_conversation_image(
    current_user: User,
    file: UploadFile = File(...),
    language: str = Form("zh"),
    diagram_id: str = Form(""),
    diagram_title: Optional[str] = Form(None),
    apply_to_library: bool = Form(True),
    canvas_review: bool = Form(False),
) -> dict:
    """Process a conversation image (hand-drawn rebuild or OCR extract).

    Empty ``diagram_id`` is canvas-only: return rebuilt mind-map spec without
    Document Summary / library writes. Canvas review also accepts a student
    drawing PDF, which is rasterized to PNG before vision.
    """
    mime = normalize_conversation_image_content_type(
        content_type=file.content_type,
        filename=file.filename,
    )
    allowed_types = ALLOWED_CONVERSATION_DIAGRAM_TYPES if canvas_review else ALLOWED_CONVERSATION_IMAGE_TYPES
    if mime not in allowed_types:
        raise HTTPException(status_code=400, detail="Unsupported image type")

    raw = await file.read()
    try:
        validate_conversation_image_bytes(raw)
        if mime == PDF_CONTENT_TYPE:
            raw = rasterize_pdf_first_page_png(raw)
            mime = "image/png"
    except ValueError as exc:
        detail = str(exc)
        status = 413 if detail == "Image too large" else 400
        raise HTTPException(status_code=status, detail=detail) from exc

    org_id = getattr(current_user, "organization_id", None)
    upload_name = file.filename or "photo.jpg"
    if mime == "image/png" and (file.filename or "").lower().endswith(".pdf"):
        upload_name = f"{upload_name.rsplit('.', 1)[0]}.png"
    try:
        result = await process_conversation_image(
            user_id=int(current_user.id),
            organization_id=int(org_id) if org_id is not None else None,
            image_bytes=raw,
            mime_type=mime,
            filename=upload_name,
            language=language,
            diagram_id=diagram_id,
            diagram_title=diagram_title,
            apply_to_library=bool(apply_to_library),
            canvas_review=bool(canvas_review),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except _PROCESS_ERRORS as exc:
        logger.warning(
            "[ConversationImage] failed user=%s: %s",
            current_user.id,
            exc,
        )
        raise HTTPException(status_code=500, detail="Image processing failed") from exc

    if result.get("mode") in {"handdrawn", "review"} and current_user.id:
        title = (diagram_title or file.filename or "hand-drawn")[:200]
        schedule_module_activity(
            user=current_user,
            organization_id=org_id,
            module="kitty",
            redis_activity_type="diagram_generation",
            details={"endpoint": "conversation_image", "mode": str(result.get("mode") or "")},
            detail=f"handdrawn title={title}",
            usage_source="mindgraph",
            usage_action="diagram_generate",
            title=title,
            prompt_preview="conversation_image_handdrawn",
            diagram_type=str(result.get("diagram_type") or "mind_map"),
            diagram_id=diagram_id,
        )
    return result
