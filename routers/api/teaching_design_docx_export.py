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
from services.dify.output_language_inputs import account_output_language
from services.mindmate.reply_docx import build_archived_reply_docx
from services.mindmate.reply_markdown_title import sanitize_docx_stem
from services.mindmate.teaching_design_flag import teaching_instruction_from_request
from services.utils.error_types import FILE_IO_ERRORS
from utils.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(tags=["export"])

_SAFE_NAME = re.compile(r"[^\w\-.\u4e00-\u9fff]+", re.UNICODE)
_MAX_MARKDOWN_CHARS = 200_000
_BUILD_ERRORS = FILE_IO_ERRORS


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
    if len(markdown) > _MAX_MARKDOWN_CHARS:
        logger.warning(
            "[TeachingDesignExport] rejected_too_large user=%s chars=%s",
            user_id,
            len(markdown),
        )
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="teaching_design_too_large",
        )
    if not teaching_instruction_from_request(body.reply_kind, markdown):
        logger.warning(
            "[TeachingDesignExport] rejected_not_flagged user=%s reply_kind=%s",
            user_id,
            body.reply_kind,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="teaching_design_not_flagged",
        )
    try:
        docx_bytes, filename = await build_archived_reply_docx(
            markdown,
            user_prompt=body.user_prompt,
            user_id=user_id,
            organization_id=organization_id,
            output_language=account_output_language(user),
        )
    except ValueError as exc:
        reason = str(exc)
        if reason == "reply_too_large":
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="teaching_design_too_large",
            ) from exc
        logger.warning(
            "[TeachingDesignExport] rejected user=%s reason=%s",
            user_id,
            reason,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="teaching_design_build_failed",
        ) from exc
    except _BUILD_ERRORS as exc:
        logger.exception(
            "[TeachingDesignExport] build_failed user=%s",
            user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="teaching_design_build_failed",
        ) from exc
    filename = f"{sanitize_docx_stem(filename.removesuffix('.docx'), 'teaching-design')}.docx"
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
