"""HTTP API for clip-teaching lessons."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from models.domain.auth import User
from services.features.clip_lessons.ai_cut import Recording, scan_events, scan_recording, waveform_events
from services.features.clip_lessons.analysis import read_analysis, run_analysis, start_analysis
from services.features.clip_lessons.comments import add_comment, delete_comment, list_comments
from services.features.clip_lessons.deck import DECK_MAX_BYTES, read_preview, run_deck_preview, store_deck
from services.features.clip_lessons.drafts import DraftBody, draft_target, read_draft, save_draft
from services.features.clip_lessons.errors import ClipLessonError
from services.features.clip_lessons.lessons import (
    attach_cos_video,
    attach_video,
    check_source,
    create_lesson,
    delete_lesson,
    get_lesson_detail,
    get_visible_lesson,
    list_lessons,
    local_video_response_path,
    play_lesson,
    rename_lesson,
    replace_chapters,
    save_sequence,
    set_trim,
    sign_cos_upload,
    sign_video_upload,
    store_local_video,
)
from services.features.clip_lessons.rules import MAX_INT, ChapterDraft, CommentBody, SequenceBody, require_manager
from utils.auth import get_current_user
from utils.auth.roles import is_school_admin
from utils.db.session_open import actor_rls_session

router = APIRouter(prefix="/api/clip-lessons", tags=["Clip teaching"])


class CreateBody(BaseModel):
    """New lesson title."""

    title: str = Field(min_length=1, max_length=200)


class RenameBody(BaseModel):
    """Administrator rename."""

    title: str = Field(min_length=1, max_length=200)


class TrimBody(BaseModel):
    """Playback window. ``trim_end_ms`` null plays through the end of the file."""

    trim_start_ms: int = Field(ge=0, le=MAX_INT)
    trim_end_ms: Optional[int] = Field(default=None, ge=0, le=MAX_INT)


class ChapterIn(BaseModel):
    """One chapter start."""

    title: str = Field(min_length=1, max_length=80)
    start_ms: int = Field(ge=0, le=MAX_INT)


class ChaptersBody(BaseModel):
    """Full chapter list."""

    chapters: list[ChapterIn] = Field(default_factory=list)


class RegisterBody(BaseModel):
    """Tencent FileId after the browser upload finishes."""

    file_id: str = Field(min_length=1, max_length=64)
    source_context: str = Field(default="", max_length=256)


class CosUploadBody(BaseModel):
    """Browser file that will be PUT straight to COS."""

    filename: str = Field(min_length=1, max_length=200)
    content_type: str = Field(default="", max_length=100)
    size_bytes: int = Field(ge=1)


class CosCompleteBody(BaseModel):
    """Logical key returned by the COS upload grant."""

    key: str = Field(min_length=1, max_length=256)


class AnalysisBody(BaseModel):
    """Finish exactly the saved sequence currently visible in the player."""

    model_config = ConfigDict(extra="forbid")
    source_version: int = Field(strict=True, ge=0, le=MAX_INT)
    revision: int = Field(strict=True, ge=1, le=MAX_INT)


def _http(exc: ClipLessonError) -> HTTPException:
    return HTTPException(status_code=exc.http_status, detail=exc.code)


@router.get("")
async def list_clip_lessons(user: User = Depends(get_current_user)) -> dict:
    """Lessons in the caller's organization."""
    try:
        async with actor_rls_session(user) as db:
            items = await list_lessons(db, user)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    return {"items": items, "can_manage": is_school_admin(user)}


@router.post("")
async def create_clip_lesson(body: CreateBody, user: User = Depends(get_current_user)) -> dict:
    """Create an empty lesson."""
    try:
        async with actor_rls_session(user) as db:
            return await create_lesson(db, user, body.title)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.get("/{lesson_id}")
async def read_clip_lesson(lesson_id: str, user: User = Depends(get_current_user)) -> dict:
    """Lesson detail."""
    try:
        async with actor_rls_session(user) as db:
            return await get_lesson_detail(db, user, lesson_id)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.patch("/{lesson_id}")
async def rename_clip_lesson(
    lesson_id: str,
    body: RenameBody,
    user: User = Depends(get_current_user),
) -> dict:
    """Administrator rename."""
    try:
        async with actor_rls_session(user) as db:
            return await rename_lesson(db, user, lesson_id, body.title)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.delete("/{lesson_id}")
async def remove_clip_lesson(lesson_id: str, user: User = Depends(get_current_user)) -> dict:
    """Administrator delete."""
    try:
        async with actor_rls_session(user) as db:
            await delete_lesson(db, user, lesson_id)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    return {"ok": True}


@router.put("/{lesson_id}/sequence")
async def save_clip_sequence(lesson_id: str, body: SequenceBody, user: User = Depends(get_current_user)) -> dict:
    """Save an ordered sequence and lesson title at the expected revision."""
    try:
        async with actor_rls_session(user) as db:
            return await save_sequence(db, user, lesson_id, body)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.get("/{lesson_id}/draft")
async def read_clip_draft(
    lesson_id: str, source_version: int, response: Response, user: User = Depends(get_current_user)
) -> dict:
    """Read only the caller's private cut for this recording."""
    response.headers["Cache-Control"] = "private, no-store"
    try:
        async with actor_rls_session(user) as db:
            target = await draft_target(db, user, lesson_id, source_version)
        return await asyncio.to_thread(read_draft, target)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.put("/{lesson_id}/draft")
async def save_clip_draft(
    lesson_id: str, body: DraftBody, response: Response, user: User = Depends(get_current_user)
) -> dict:
    """Save the caller's private cut without editing the shared lesson."""
    response.headers["Cache-Control"] = "private, no-store"
    try:
        async with actor_rls_session(user) as db:
            target = await draft_target(db, user, lesson_id, body.source_version)
        return await asyncio.to_thread(save_draft, target, body)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.put("/{lesson_id}/trim")
async def save_clip_trim(
    lesson_id: str,
    body: TrimBody,
    user: User = Depends(get_current_user),
) -> dict:
    """Save the playback window."""
    try:
        async with actor_rls_session(user) as db:
            return await set_trim(db, user, lesson_id, body.trim_start_ms, body.trim_end_ms)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.put("/{lesson_id}/chapters")
async def save_clip_chapters(
    lesson_id: str,
    body: ChaptersBody,
    user: User = Depends(get_current_user),
) -> dict:
    """Replace timeline chapters."""
    drafts = [ChapterDraft(title=item.title, start_ms=item.start_ms) for item in body.chapters]
    try:
        async with actor_rls_session(user) as db:
            return await replace_chapters(db, user, lesson_id, drafts)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.post("/{lesson_id}/uploads/cos")
async def sign_clip_cos_upload(lesson_id: str, body: CosUploadBody, user: User = Depends(get_current_user)) -> dict:
    """Presigned PUT for a school administrator. The bytes never pass through this server."""
    try:
        async with actor_rls_session(user) as db:
            return await sign_cos_upload(db, user, lesson_id, body.filename, body.content_type, body.size_bytes)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.post("/{lesson_id}/video/complete")
async def complete_clip_cos_upload(
    lesson_id: str,
    body: CosCompleteBody,
    revision: int | None = None,
    user: User = Depends(get_current_user),
) -> dict:
    """Attach a recording after the browser PUT to COS succeeds."""
    try:
        async with actor_rls_session(user) as db:
            return await attach_cos_video(db, user, lesson_id, body.key, revision)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.post("/{lesson_id}/uploads/sign")
async def sign_clip_upload(lesson_id: str, user: User = Depends(get_current_user)) -> dict:
    """Upload signature for a school administrator."""
    try:
        async with actor_rls_session(user) as db:
            return await sign_video_upload(db, user, lesson_id)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.post("/{lesson_id}/media")
async def register_clip_media(
    lesson_id: str,
    body: RegisterBody,
    revision: int | None = None,
    user: User = Depends(get_current_user),
) -> dict:
    """Attach a finished Tencent upload."""
    try:
        async with actor_rls_session(user) as db:
            return await attach_video(db, user, lesson_id, body.file_id, body.source_context, revision)
    except ClipLessonError as exc:
        raise _http(exc) from exc


_VIDEO_READ_CAP = 100 * 1024 * 1024 + 1


@router.post("/{lesson_id}/video")
async def upload_clip_video(
    lesson_id: str,
    revision: int | None = None,
    user: User = Depends(get_current_user),
    upload: UploadFile = File(...),
) -> dict:
    """Store the clip on this development machine."""
    try:
        require_manager(user)
        raw = await upload.read(_VIDEO_READ_CAP)
        async with actor_rls_session(user) as db:
            return await store_local_video(db, user, lesson_id, upload.filename or "", raw, revision)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.get("/{lesson_id}/video")
async def read_clip_video(
    lesson_id: str, source_version: int | None = None, user: User = Depends(get_current_user)
) -> FileResponse:
    """Stream the development-machine clip. The browser sends the session cookie."""
    try:
        async with actor_rls_session(user) as db:
            lesson = await get_visible_lesson(db, user, lesson_id)
            check_source(lesson, source_version)
            path, media_type = local_video_response_path(lesson)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, no-store"})


@router.get("/{lesson_id}/play")
async def play_clip_lesson(
    lesson_id: str, source_version: int | None = None, user: User = Depends(get_current_user)
) -> dict:
    """Play token for organization members."""
    try:
        async with actor_rls_session(user) as db:
            return await play_lesson(db, user, lesson_id, source_version)
    except ClipLessonError as exc:
        raise _http(exc) from exc


async def _audio_stream(
    lesson_id: str, source_version: int, user: User, events: Callable[[Recording], AsyncIterator[str]]
) -> StreamingResponse:
    try:
        async with actor_rls_session(user) as db:
            recording = await scan_recording(db, user, lesson_id, source_version)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    return StreamingResponse(
        events(recording),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "private, no-store", "X-Accel-Buffering": "no"},
    )


@router.get("/{lesson_id}/waveform")
async def read_clip_waveform(
    lesson_id: str, source_version: int, user: User = Depends(get_current_user)
) -> StreamingResponse:
    """Read source-time audio peaks without running speech detection or transcription."""
    return await _audio_stream(lesson_id, source_version, user, waveform_events)


@router.post("/{lesson_id}/ai-cut")
async def scan_clip_speech(
    lesson_id: str, source_version: int, user: User = Depends(get_current_user)
) -> StreamingResponse:
    """Suggest source-time gaps without sending the draft or its audio to a provider."""
    return await _audio_stream(lesson_id, source_version, user, scan_events)


@router.get("/{lesson_id}/analysis")
async def read_clip_analysis(lesson_id: str, user: User = Depends(get_current_user)) -> dict:
    """Read sequence-time captions and activities. Viewing never starts generation."""
    try:
        async with actor_rls_session(user) as db:
            return await read_analysis(db, user, lesson_id)
    except ClipLessonError as exc:
        raise _http(exc) from exc


@router.post("/{lesson_id}/analysis")
async def generate_clip_analysis(
    lesson_id: str,
    body: AnalysisBody,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
) -> dict:
    """Finish the saved cut and start or resume its analysis."""
    try:
        async with actor_rls_session(user) as db:
            result, job = await start_analysis(db, user, lesson_id, body.source_version, body.revision)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    if job is not None:
        background.add_task(run_analysis, job)
    return result


@router.post("/{lesson_id}/deck")
async def upload_clip_deck(
    lesson_id: str,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    upload: UploadFile = File(...),
) -> dict:
    """Store a PPTX and convert it to a preview PDF after the response."""
    try:
        require_manager(user)
        raw = await upload.read(DECK_MAX_BYTES + 1)
        filename = upload.filename or ""
        if len(raw) > DECK_MAX_BYTES:
            raise ClipLessonError("deck_too_large", 413)
        if not filename.lower().endswith(".pptx"):
            raise ClipLessonError("deck_invalid", 400)
        async with actor_rls_session(user) as db:
            stored_id = await store_deck(db, user, lesson_id, raw)
            detail = await get_lesson_detail(db, user, stored_id)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    background.add_task(run_deck_preview, stored_id)
    return detail


@router.get("/{lesson_id}/deck/preview")
async def read_clip_preview(lesson_id: str, user: User = Depends(get_current_user)) -> Response:
    """PDF bytes for the slide strip."""
    try:
        async with actor_rls_session(user) as db:
            lesson = await get_visible_lesson(db, user, lesson_id)
            data = read_preview(lesson.preview_pdf_key, lesson.preview_status)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    return Response(content=data, media_type="application/pdf", headers={"Cache-Control": "no-store"})


@router.get("/{lesson_id}/comments")
async def read_clip_comments(lesson_id: str, user: User = Depends(get_current_user)) -> dict:
    """Comment thread."""
    try:
        async with actor_rls_session(user) as db:
            items = await list_comments(db, user, lesson_id)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    return {"items": items}


@router.post("/{lesson_id}/comments")
async def create_clip_comment(
    lesson_id: str,
    body: CommentBody,
    user: User = Depends(get_current_user),
) -> dict:
    """Add a comment or a reply."""
    try:
        async with actor_rls_session(user) as db:
            items = await add_comment(db, user, lesson_id, body)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    return {"items": items}


@router.delete("/{lesson_id}/comments/{comment_id}")
async def remove_clip_comment(
    lesson_id: str,
    comment_id: int,
    user: User = Depends(get_current_user),
) -> dict:
    """Soft-delete a comment."""
    try:
        async with actor_rls_session(user) as db:
            items = await delete_comment(db, user, lesson_id, comment_id)
    except ClipLessonError as exc:
        raise _http(exc) from exc
    return {"items": items}
