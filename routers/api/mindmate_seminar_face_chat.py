"""Save a seminar face-to-face transcript onto COS as it is recorded."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from models.domain.auth import User
from models.domain.mindmate_seminar import MindmateSeminarSession
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from services.features.mindmate_seminar.background_files import load_folder_session
from services.features.mindmate_seminar.face_chat_audio import (
    FACE_CHAT_AUDIO_MAX_BYTES,
    read_face_chat_audio,
    upsert_face_chat_audio,
)
from services.features.mindmate_seminar.face_chat_files import (
    announce_face_chat_status,
    face_chat_locked_file_id,
    hold_face_chat_lock,
    list_face_chat_documents,
    publish_face_chat_text,
    release_face_chat_lock,
    upsert_face_chat_document,
)
from services.features.mindmate_seminar.group_members import user_observes_seminar
from services.utils.error_types import DATABASE_ERRORS
from utils.auth import get_current_user

router = APIRouter()
logger = logging.getLogger(__name__)

_STATUS = {
    "room_not_found": status.HTTP_404_NOT_FOUND,
    "forbidden": status.HTTP_403_FORBIDDEN,
    "file_missing": status.HTTP_404_NOT_FOUND,
    "empty_reply": status.HTTP_400_BAD_REQUEST,
    "file_too_large": status.HTTP_400_BAD_REQUEST,
    "file_type": status.HTTP_400_BAD_REQUEST,
    "file_limit": status.HTTP_400_BAD_REQUEST,
    "face_chat_busy": status.HTTP_409_CONFLICT,
    "upload_failed": status.HTTP_503_SERVICE_UNAVAILABLE,
}


class FaceChatSaveBody(BaseModel):
    """One markdown snapshot of the in-person notes."""

    content: str = Field(..., min_length=1, max_length=400_000)
    filename: str = Field(default="", max_length=180)
    file_id: str = Field(default="", max_length=36)
    token: str = Field(default="", max_length=64, pattern=r"^[A-Za-z0-9-]*$")
    fresh: bool = False


class FaceChatLockBody(BaseModel):
    """Client token for the one live recorder in this seminar."""

    token: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    refresh: bool = False


class FaceChatLiveBody(BaseModel):
    """Transcript snapshot to fan out while the microphone is still open."""

    content: str = Field(..., min_length=1, max_length=400_000)
    token: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")


def _http_error(exc: ValueError) -> HTTPException:
    code = str(exc)
    return HTTPException(status_code=_STATUS.get(code, status.HTTP_400_BAD_REQUEST), detail=code)


async def _writable_session(current_user: User, session_id: str) -> MindmateSeminarSession:
    """Load a seminar the caller may record in."""
    try:
        session = await load_folder_session(current_user, session_id)
    except ValueError as exc:
        raise _http_error(exc) from exc
    if await user_observes_seminar(session.id, int(current_user.id)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="observer_readonly")
    return session


@router.get("/{session_id}/face-chat/sessions")
async def list_seminar_face_chat_sessions(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """List timestamped face-to-face markdown saved for this seminar."""
    await check_endpoint_rate_limit(
        "mindmate_seminar_face_chat_sessions",
        get_rate_limit_identifier(current_user, request),
        max_requests=60,
        window_seconds=60,
    )
    session = await _writable_session(current_user, session_id)
    return {"items": await list_face_chat_documents(session.id)}


@router.put("/{session_id}/face-chat")
async def save_seminar_face_chat(
    session_id: str,
    body: FaceChatSaveBody,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Overwrite the live face-to-face markdown for this recorder."""
    await check_endpoint_rate_limit(
        "mindmate_seminar_face_chat",
        get_rate_limit_identifier(current_user, request),
        max_requests=40,
        window_seconds=60,
    )
    session = await _writable_session(current_user, session_id)
    try:
        saved = await upsert_face_chat_document(
            session,
            current_user,
            content=body.content,
            filename=body.filename,
            file_id=body.file_id,
            token=body.token,
            fresh=body.fresh,
        )
    except ValueError as exc:
        raise _http_error(exc) from exc
    except DATABASE_ERRORS:
        logger.exception(
            "[SeminarFaceChat] save failed user=%s session=%s",
            current_user.id,
            session_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="upload_failed",
        ) from None
    return saved


@router.put("/{session_id}/face-chat/audio")
async def save_seminar_face_chat_audio(
    session_id: str,
    request: Request,
    file_id: str = Form(..., min_length=36, max_length=36),
    token: str = Form(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$"),
    audio: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Store the microphone WAV next to the original transcript."""
    await check_endpoint_rate_limit(
        "mindmate_seminar_face_chat_audio",
        get_rate_limit_identifier(current_user, request),
        max_requests=12,
        window_seconds=60,
    )
    session = await _writable_session(current_user, session_id)
    data = await audio.read(FACE_CHAT_AUDIO_MAX_BYTES + 1)
    try:
        saved = await upsert_face_chat_audio(
            session,
            current_user,
            parent_file_id=file_id,
            token=token,
            data=data,
        )
    except ValueError as exc:
        raise _http_error(exc) from exc
    except DATABASE_ERRORS:
        logger.exception(
            "[SeminarFaceChat] audio save failed user=%s session=%s",
            current_user.id,
            session_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="upload_failed",
        ) from None
    return saved


@router.get("/{session_id}/face-chat/audio")
async def read_seminar_face_chat_audio(
    session_id: str,
    request: Request,
    file_id: str = Query(..., min_length=36, max_length=36),
    current_user: User = Depends(get_current_user),
):
    """Return the WAV for one saved face-chat transcript. Observers may listen."""
    await check_endpoint_rate_limit(
        "mindmate_seminar_face_chat_audio_read",
        get_rate_limit_identifier(current_user, request),
        max_requests=30,
        window_seconds=60,
    )
    try:
        session = await load_folder_session(current_user, session_id)
        data, filename = await read_face_chat_audio(session.id, file_id)
    except ValueError as exc:
        raise _http_error(exc) from exc
    return Response(
        content=data,
        media_type="audio/wav",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.post("/{session_id}/face-chat/claim")
async def claim_seminar_face_chat(
    session_id: str,
    body: FaceChatLockBody,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Take or refresh the single recorder lock before the microphone opens."""
    await check_endpoint_rate_limit(
        "mindmate_seminar_face_chat_claim",
        get_rate_limit_identifier(current_user, request),
        max_requests=80,
        window_seconds=60,
    )
    session = await _writable_session(current_user, session_id)
    held = await hold_face_chat_lock(
        session.code,
        int(current_user.id),
        body.token,
        refresh=body.refresh,
    )
    if not held:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="face_chat_busy")
    if not body.refresh:
        await announce_face_chat_status(session.code, "started", current_user)
    return {"ok": True}


@router.post("/{session_id}/face-chat/release")
async def release_seminar_face_chat(
    session_id: str,
    body: FaceChatLockBody,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Release the recorder lock when this client stops."""
    await check_endpoint_rate_limit(
        "mindmate_seminar_face_chat_release",
        get_rate_limit_identifier(current_user, request),
        max_requests=30,
        window_seconds=60,
    )
    session = await _writable_session(current_user, session_id)
    released = await release_face_chat_lock(session.code, int(current_user.id), body.token)
    if released:
        await announce_face_chat_status(session.code, "stopped", current_user)
    return {"ok": True}


@router.post("/{session_id}/face-chat/live")
async def publish_seminar_face_chat(
    session_id: str,
    body: FaceChatLiveBody,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Fan the live transcript to every teacher in this seminar."""
    await check_endpoint_rate_limit(
        "mindmate_seminar_face_chat_live",
        get_rate_limit_identifier(current_user, request),
        max_requests=40,
        window_seconds=60,
    )
    session = await _writable_session(current_user, session_id)
    file_id = await face_chat_locked_file_id(session.code, int(current_user.id), body.token)
    try:
        await publish_face_chat_text(
            session.code,
            current_user,
            body.token,
            body.content,
            file_id=file_id,
        )
    except ValueError as exc:
        raise _http_error(exc) from exc
    return {"ok": True}
