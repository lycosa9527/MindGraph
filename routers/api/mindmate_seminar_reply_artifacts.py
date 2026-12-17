"""Archive a MindMate seminar reply as a Word artifact."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from models.domain.auth import User
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from services.features.mindmate_seminar.background_files import (
    list_reply_artifacts,
    list_shelved_diagram_visuals,
    load_folder_session,
)
from services.features.mindmate_seminar.group_members import user_observes_seminar
from services.features.mindmate_seminar.reply_artifacts import archive_assistant_reply
from services.features.mindmate_seminar.seminar_file_storage import seminar_file_failure_reason
from services.features.mindmate_seminar.transcript_visuals import (
    list_transcript_visuals,
    merge_diagram_visuals,
)
from services.mindmate.teaching_design_template_store import DOCX_READ_ERRORS
from services.utils.error_types import DATABASE_ERRORS
from utils.auth import get_current_user

router = APIRouter()
logger = logging.getLogger(__name__)

_STATUS = {
    "room_not_found": status.HTTP_404_NOT_FOUND,
    "forbidden": status.HTTP_403_FORBIDDEN,
    "message_not_found": status.HTTP_404_NOT_FOUND,
    "empty_reply": status.HTTP_400_BAD_REQUEST,
    "reply_too_large": status.HTTP_413_CONTENT_TOO_LARGE,
    "file_too_large": status.HTTP_400_BAD_REQUEST,
    "file_type": status.HTTP_400_BAD_REQUEST,
    "file_limit": status.HTTP_400_BAD_REQUEST,
    "name_too_long": status.HTTP_400_BAD_REQUEST,
    "permission_denied": status.HTTP_403_FORBIDDEN,
    "upload_failed": status.HTTP_503_SERVICE_UNAVAILABLE,
}


class ReplyArtifactBody(BaseModel):
    """Which stored assistant reply to turn into a Word artifact."""

    message_id: int = Field(..., ge=1)


def _http_error(exc: ValueError) -> HTTPException:
    code = str(exc)
    return HTTPException(status_code=_STATUS.get(code, status.HTTP_400_BAD_REQUEST), detail=code)


@router.get("/{session_id}/reply-artifacts")
async def list_seminar_reply_artifacts(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """List 产物: archived files plus diagrams and documents from the full transcript."""
    await check_endpoint_rate_limit(
        "mindmate_seminar_reply_artifacts_list",
        get_rate_limit_identifier(current_user, request),
        max_requests=60,
        window_seconds=60,
    )
    try:
        session = await load_folder_session(current_user, session_id)
    except ValueError as exc:
        raise _http_error(exc) from exc
    items = await list_reply_artifacts(session.id)
    visuals = await list_transcript_visuals(session.id)
    shelved = await list_shelved_diagram_visuals(session.id)
    visuals["diagrams"] = merge_diagram_visuals(visuals["diagrams"], shelved)
    return {"items": items, **visuals}


@router.post("/{session_id}/reply-artifacts", status_code=status.HTTP_201_CREATED)
async def create_seminar_reply_artifact(
    session_id: str,
    body: ReplyArtifactBody,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Turn one stored assistant reply into a Word file and keep it in 产物."""
    await check_endpoint_rate_limit(
        "mindmate_seminar_reply_artifacts",
        get_rate_limit_identifier(current_user, request),
        max_requests=12,
        window_seconds=60,
    )
    try:
        session = await load_folder_session(current_user, session_id)
    except ValueError as exc:
        raise _http_error(exc) from exc
    if await user_observes_seminar(session.id, int(current_user.id)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="observer_readonly")
    try:
        saved = await archive_assistant_reply(
            session,
            message_id=body.message_id,
            uploader_user_id=int(current_user.id),
            room_code=session.code,
        )
    except ValueError as exc:
        logger.warning(
            "[SeminarArtifact] archive rejected session=%s message=%s reason=%s",
            session_id,
            body.message_id,
            exc,
        )
        raise _http_error(exc) from exc
    except (FileNotFoundError, *DOCX_READ_ERRORS) as exc:
        reason = seminar_file_failure_reason(exc)
        if reason in {"name_too_long", "permission_denied"}:
            logger.warning(
                "[SeminarArtifact] archive rejected session=%s message=%s reason=%s",
                session_id,
                body.message_id,
                reason,
            )
            raise HTTPException(status_code=_STATUS[reason], detail=reason) from exc
        logger.warning(
            "[SeminarArtifact] docx build failed session=%s message=%s reason=%s",
            session_id,
            body.message_id,
            reason,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="reply_docx_failed",
        ) from exc
    except DATABASE_ERRORS as exc:
        logger.exception(
            "[SeminarArtifact] archive failed session=%s message=%s reason=%s",
            session_id,
            body.message_id,
            seminar_file_failure_reason(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="upload_failed",
        ) from exc
    return saved
