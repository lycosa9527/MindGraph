"""Chrome extension: a video's audio becomes a teaching-design docx.

The browser fetches the soundtrack and uploads it. This route stores a job,
returns immediately, and the popup polls until the document is ready.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import re
from typing import NoReturn
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from services.knowledge.extension_video_audio import MAX_VIDEO_AUDIO_BYTES, VideoLessonError
from services.knowledge.extension_video_lesson import (
    create_video_lesson_job,
    read_video_lesson_docx,
    read_video_lesson_status,
    run_video_lesson_job,
)
from services.learning_space.ai_gate import assert_student_ai_capability
from utils.auth import get_current_user

router = APIRouter(tags=["extension"])

_JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,80}$")
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")
_DOCX_MEDIA = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_STATUS_FOR_CODE = {
    "empty_audio": 400,
    "not_audio": 400,
    "audio_too_large": 413,
    "ffmpeg_required": 503,
    "ffmpeg_failed": 502,
    "asr_failed": 502,
    "empty_transcript": 502,
    "llm_failed": 502,
    "docx_failed": 502,
    "redis_unavailable": 503,
    "save_failed": 503,
    "job_not_found": 404,
    "not_ready": 409,
}


def _raise_lesson(exc: VideoLessonError) -> NoReturn:
    """Map a lesson error code onto the HTTP status the popup understands."""
    status = _STATUS_FOR_CODE.get(exc.code, 500)
    raise HTTPException(status_code=status, detail=exc.code) from exc


def _teacher_name(user: User) -> str:
    """Name printed on the lesson plan when the transcript does not name a teacher."""
    name = getattr(user, "name", None)
    if isinstance(name, str):
        return name.strip()[:80]
    return ""


def _organization_id(user: User) -> int | None:
    """Organization for token accounting. Missing stays unset."""
    raw = getattr(user, "organization_id", None)
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw
    return None


async def _read_limited(file: UploadFile) -> bytes:
    """Read the upload, stopping once it passes the audio limit."""
    chunks: list[bytes] = []
    total = 0
    while True:
        block = await file.read(1024 * 1024)
        if not block:
            break
        if total + len(block) > MAX_VIDEO_AUDIO_BYTES:
            raise VideoLessonError("audio_too_large")
        chunks.append(block)
        total += len(block)
    return b"".join(chunks)


def _content_disposition(title: str) -> str:
    """HTTP headers are latin-1; the UTF-8 filename keeps a Chinese course name."""
    raw = (title or "").strip().replace("\r", "").replace("\n", "")[:80] or "lesson"
    filename = raw if raw.lower().endswith(".docx") else f"{raw}.docx"
    ascii_raw = filename.encode("ascii", "ignore").decode("ascii")
    if ascii_raw.lower().endswith(".docx"):
        ascii_raw = ascii_raw[:-5]
    ascii_stem = _SAFE_NAME.sub("-", ascii_raw).strip("._- ")
    if ascii_stem.lower() in {"doc", "docx"}:
        ascii_stem = ""
    ascii_name = f"{ascii_stem or 'lesson'}.docx"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def _known_job_id(job_id: str) -> None:
    """Reject ids we could not have issued."""
    if not _JOB_ID_RE.fullmatch(job_id):
        raise HTTPException(status_code=404, detail="job_not_found")


def _accepted_purpose(raw: str) -> str:
    """Lesson export writes a document. A mind map only needs the transcript."""
    value = (raw or "").strip().lower()
    if value in {"lesson", "transcript"}:
        return value
    raise HTTPException(status_code=400, detail="invalid_purpose")


@router.post("/extension/video_teaching_design", status_code=202)
async def extension_video_teaching_design(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    language: str = Form("zh"),
    page_title: str = Form(""),
    purpose: str = Form("lesson"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> dict[str, str]:
    """Accept a soundtrack and start transcription. The docx is fetched later."""
    await assert_student_ai_capability(db, current_user, request, "file_generate")
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "extension_video_teaching_design",
        identifier,
        max_requests=4,
        window_seconds=600,
    )
    accepted_purpose = _accepted_purpose(purpose)
    try:
        raw = await _read_limited(file)
    except VideoLessonError as exc:
        _raise_lesson(exc)
    if not raw:
        raise HTTPException(status_code=400, detail="empty_audio")
    try:
        job_id = await create_video_lesson_job(
            raw,
            user_id=int(current_user.id),
            organization_id=_organization_id(current_user),
            title=(page_title or "").strip()[:200],
            teacher_name=_teacher_name(current_user),
            language=(language or "zh").strip()[:16],
            purpose=accepted_purpose,
        )
    except VideoLessonError as exc:
        _raise_lesson(exc)
    background_tasks.add_task(run_video_lesson_job, job_id)
    return {"job_id": job_id}


@router.get("/extension/video_teaching_design/{job_id}")
async def extension_video_teaching_design_status(
    job_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> dict[str, str]:
    """Return the stage the Capture tab is waiting on."""
    await assert_student_ai_capability(db, current_user, request, "file_generate")
    _known_job_id(job_id)
    try:
        return await read_video_lesson_status(job_id, int(current_user.id))
    except VideoLessonError as exc:
        _raise_lesson(exc)


@router.get("/extension/video_teaching_design/{job_id}/docx")
async def extension_video_teaching_design_docx(
    job_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> FileResponse:
    """Download the finished lesson plan."""
    await assert_student_ai_capability(db, current_user, request, "file_generate")
    _known_job_id(job_id)
    try:
        path, title = await read_video_lesson_docx(job_id, int(current_user.id))
    except VideoLessonError as exc:
        _raise_lesson(exc)
    return FileResponse(
        path,
        media_type=_DOCX_MEDIA,
        headers={"Content-Disposition": _content_disposition(title)},
    )
