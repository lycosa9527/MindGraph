"""Export a MindMate teaching-instruction reply as a Word document."""

from __future__ import annotations

import logging
import re
import time
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from models.domain.auth import User
from services.mindmate.teaching_design_export_build import (
    TeachingDesignBuildError,
    build_teaching_design_docx,
)
from utils.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(tags=["export"])

_SAFE_NAME = re.compile(r"[^\w\-.\u4e00-\u9fff]+", re.UNICODE)


class TeachingDesignExportBody(BaseModel):
    """JSON body for teaching-instruction Word export."""

    assistant_markdown: str = Field(..., min_length=1)
    reply_kind: str | None = None
    user_prompt: str | None = None


def _content_disposition(filename: str) -> str:
    """HTTP headers are latin-1; use RFC 5987 for non-ASCII titles."""
    ascii_raw = filename.encode("ascii", "ignore").decode("ascii")
    if ascii_raw.lower().endswith(".docx"):
        ascii_raw = ascii_raw[:-5]
    ascii_stem = _SAFE_NAME.sub("-", ascii_raw).strip("._- ")
    if ascii_stem.lower() in {"doc", "docx"}:
        ascii_stem = ""
    ascii_stem = ascii_stem or "teaching-design"
    ascii_name = f"{ascii_stem}.docx"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def _user_id(user: User) -> int | None:
    raw_id = getattr(user, "id", None)
    if raw_id is None:
        return None
    return int(raw_id)


def _http_from_build(error: TeachingDesignBuildError) -> HTTPException:
    if error.detail == "teaching_design_too_large":
        return HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=error.detail,
        )
    if error.detail == "teaching_design_build_failed":
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=error.detail,
        )
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error.detail)


@router.post("/export_teaching_design_docx")
async def export_teaching_design_docx(
    body: TeachingDesignExportBody,
    user: User = Depends(get_current_user),
) -> Response:
    """Turn a flagged MindMate teaching-instruction reply into a Word file."""
    started = time.monotonic()
    user_id = _user_id(user)
    organization_id = getattr(user, "organization_id", None)
    markdown = body.assistant_markdown.strip()
    logger.info(
        "[TeachingDesignExport] start user=%s org=%s markdown_chars=%s reply_kind=%s",
        user_id,
        organization_id,
        len(markdown),
        body.reply_kind,
    )
    try:
        docx_bytes, filename = await build_teaching_design_docx(
            user,
            body.assistant_markdown,
            body.reply_kind,
            body.user_prompt,
        )
    except TeachingDesignBuildError as exc:
        if exc.detail == "teaching_design_too_large":
            logger.warning(
                "[TeachingDesignExport] rejected_too_large user=%s chars=%s",
                user_id,
                len(markdown),
            )
        elif exc.detail == "teaching_design_not_flagged":
            logger.warning(
                "[TeachingDesignExport] rejected_not_flagged user=%s reply_kind=%s",
                user_id,
                body.reply_kind,
            )
        elif exc.detail == "teaching_design_build_failed":
            logger.exception(
                "[TeachingDesignExport] build_failed user=%s",
                user_id,
            )
        else:
            logger.warning(
                "[TeachingDesignExport] rejected user=%s reason=%s",
                user_id,
                exc.detail,
            )
        raise _http_from_build(exc) from exc
    elapsed_ms = int((time.monotonic() - started) * 1000)
    logger.info(
        "[TeachingDesignExport] done user=%s filename=%s bytes=%s elapsed_ms=%s",
        user_id,
        filename,
        len(docx_bytes),
        elapsed_ms,
    )
    return Response(
        content=docx_bytes,
        media_type=("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        headers={"Content-Disposition": _content_disposition(filename)},
    )
