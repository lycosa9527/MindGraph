"""Expert-only team production routes, mounted inside the private training-center router."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from models.domain.auth import User
from models.domain.training_center import TrainingCenterJob
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.hls_access import (
    RENDITIONS,
    hls_prefix,
    iter_hls_body,
    load_hls_playlist,
    open_segment_body,
    playback_playlist,
    read_hls_key,
    segment_name_ok,
)
from services.features.training_center.quiz_bank import QUESTION_COUNT, QuizQuestion
from services.features.training_center.store import save_course_cover
from services.features.training_center.studio_library import LessonAssets, catalog_lesson, course_assets
from services.features.training_center.studio_release import clean_discarded, preflight, release_job
from services.features.training_center.studio_reports import CourseReport, course_reports
from services.features.training_center.studio_review import read_thumbnail, review_data, revise
from services.features.training_center.studio_upload import (
    MAX_VIDEO_BYTES,
    PART_BYTES,
    abort_upload,
    accept_part,
    create_job,
    video_key,
)
from services.features.training_center.validate import MAX_DURATION_MS, clean_title
from utils.auth import get_current_user
from utils.db.session_open import system_rls_session

_PRIVATE = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_STATUS = {
    "not_found": 404,
    "conflict": 409,
    "forbidden": 403,
    "catalog_unavailable": 503,
    "upload_failed": 502,
    "cover_failed": 502,
}


class _Input(BaseModel):
    """Do not accept course ownership, processing state or storage paths from a client."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class _Version(_Input):
    """Every team action must target the version the author actually saw."""

    version: int = Field(ge=1)


class ReleaseBody(_Version):
    """Legacy clients may release into drafts, but never silently into a live course."""

    course_status: Literal["draft", "published"] = "draft"


class _Details(_Input):
    """Lesson metadata editable until release."""

    title: str = Field(min_length=1, max_length=200)
    sort_order: int = Field(ge=0, le=1000)


class NewUpload(_Details):
    """A single MP4, split into bounded requests that fit the existing ingress limits."""

    size: int = Field(ge=12, le=MAX_VIDEO_BYTES)
    request_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{16,64}$")


class TimedLine(_Input):
    """Cues have whole-second resolution in the MindSchool transcript format."""

    start_ms: int = Field(ge=0, lt=MAX_DURATION_MS, multiple_of=1000)
    text: str = Field(min_length=1, max_length=8192, pattern=r"^[^\r\n]+$")


class Review(_Details, _Version):
    """An empty question list explicitly requests a new bank from the edited transcript."""

    cues: list[TimedLine] = Field(min_length=1, max_length=MAX_DURATION_MS // 1000)
    questions: list[dict[str, Any]] = Field(max_length=QUESTION_COUNT)

    def checked_questions(self) -> list[QuizQuestion]:
        """Validate JSON arrays against the same strict tuple schema as stored banks."""
        try:
            return [QuizQuestion.model_validate_json(json.dumps(row)) for row in self.questions]
        except ValueError as exc:
            raise TrainingCenterError("bad_quiz") from exc


async def _studio_errors() -> AsyncIterator[None]:
    try:
        yield
    except TrainingCenterError as exc:
        raise HTTPException(status_code=_STATUS.get(exc.code, 400), detail=exc.code) from exc


async def _session() -> AsyncIterator[AsyncSession]:
    async with system_rls_session() as db:
        yield db


router = APIRouter(prefix="/studio", dependencies=[Depends(_studio_errors)])
_Db = Annotated[AsyncSession, Depends(_session)]
_Author = Annotated[User, Depends(get_current_user)]


async def _job(db: AsyncSession, job_id: str, *, lock: bool = False, version: int | None = None) -> TrainingCenterJob:
    job = await db.get(TrainingCenterJob, job_id, with_for_update=lock, populate_existing=lock)
    if not job:
        raise TrainingCenterError("not_found")
    if version is not None and job.version != version:
        raise TrainingCenterError("conflict")
    return job


def _item(job: TrainingCenterJob) -> dict[str, Any]:
    return {
        "id": job.id,
        "course_id": job.course_id,
        "title": job.title,
        "sort_order": job.sort_order,
        "size": job.size,
        "uploaded": job.uploaded,
        "state": job.state,
        "error": job.error,
        "version": job.version,
        "duration_ms": job.duration_ms,
        "thumbnail_url": f"/api/certification/center/studio/jobs/{job.id}/thumbnail" if job.thumbnail_key else "",
        "has_captions": bool(job.caption_digest),
        "has_quiz": bool(job.quiz_digest),
    }


@router.get("/reports")
async def studio_reports(db: _Db) -> dict[str, list[CourseReport]]:
    """Return aggregate counts for published courses in this environment."""
    return {"courses": await course_reports(db)}


@router.get("/courses/{course_id}/assets")
async def studio_assets(course_id: str) -> dict[str, list[LessonAssets]]:
    """Read the current course's file inventory independently of this server's jobs."""
    return {"items": await asyncio.to_thread(course_assets, course_id)}


@router.get("/jobs")
async def list_studio_jobs(db: _Db) -> dict[str, Any]:
    """One poll covers every course, including work being processed for other authors."""
    query = (
        select(TrainingCenterJob)
        .options(defer(TrainingCenterJob.parts), defer(TrainingCenterJob.upload_id))
        .order_by(TrainingCenterJob.course_id, TrainingCenterJob.sort_order, TrainingCenterJob.title)
    )
    return {"items": [_item(row) for row in await db.scalars(query)]}


@router.post("/courses/{course_id}/jobs")
async def create_studio_job(course_id: str, body: NewUpload, db: _Db, user: _Author) -> dict[str, Any]:
    """Allocate one private multipart upload for this course."""
    job = await create_job(db, course_id, int(user.id), body.title, body.sort_order, body.size, body.request_id)
    result = _item(job)
    await db.commit()
    return result


@router.put("/jobs/{job_id}/parts/{part}")
async def upload_studio_part(job_id: str, part: int, file: UploadFile, db: _Db, user: _Author) -> dict[str, Any]:
    """Only the initiating author may supply bytes; the entire team may review them."""
    if part < 1:
        raise TrainingCenterError("bad_video")
    raw = await file.read(PART_BYTES + 1)
    job = await _job(db, job_id, lock=True)
    await accept_part(job, int(user.id), part, raw)
    result = _item(job)
    await db.commit()
    return result


@router.get("/jobs/{job_id}/thumbnail")
async def studio_thumbnail(job_id: str, db: _Db) -> Response:
    """Stream a verified poster without revealing a private COS address."""
    job = await _job(db, job_id)
    raw, mime = await asyncio.to_thread(read_thumbnail, job)
    return Response(raw, media_type=mime, headers=_PRIVATE)


@router.get("/jobs/{job_id}/preview/{asset}")
async def studio_preview(job_id: str, asset: str, db: _Db) -> Response:
    """Author-only preview of staged HLS; seeking here never records learning credit."""
    job = await _job(db, job_id)
    prefix = hls_prefix(video_key(job))
    if not job.duration_ms or not prefix:
        raise TrainingCenterError("not_found")
    await db.commit()
    return await _preview_asset(prefix, asset)


@router.get("/lessons/{lesson_id}/preview/{asset:path}")
async def studio_lesson_preview(lesson_id: str, asset: str) -> Response:
    """Seek through a catalog lesson as an author, without starting a learner session."""
    quality, separator, name = asset.rpartition("/")
    if separator and quality not in RENDITIONS:
        raise TrainingCenterError("not_found")
    lesson = await asyncio.to_thread(catalog_lesson, lesson_id)
    key = lesson["object_key"]
    prefix = hls_prefix(key, quality)
    if not prefix:
        raise TrainingCenterError("not_found")
    if not quality and name == "index.m3u8":
        text = await asyncio.to_thread(playback_playlist, key)
        if not text:
            raise TrainingCenterError("not_found")
        return Response(text, media_type="application/vnd.apple.mpegurl", headers=_PRIVATE)
    return await _preview_asset(prefix, name)


async def _preview_asset(prefix: str, asset: str) -> Response:
    """Serve only the rewritten playlist, its key and segments present in the playlist."""
    if asset == "key":
        raw = await asyncio.to_thread(read_hls_key, prefix)
        if not raw:
            raise TrainingCenterError("not_found")
        return Response(raw, media_type="application/octet-stream", headers=_PRIVATE)
    if asset != "index.m3u8" and not segment_name_ok(asset):
        raise TrainingCenterError("not_found")
    playlist = await asyncio.to_thread(load_hls_playlist, prefix)
    if not playlist:
        raise TrainingCenterError("not_found")
    if asset == "index.m3u8":
        return Response(playlist.text, media_type="application/vnd.apple.mpegurl", headers=_PRIVATE)
    if asset not in playlist.starts:
        raise TrainingCenterError("not_found")
    handle = await open_segment_body(f"{prefix}{asset}")
    return StreamingResponse(iter_hls_body(handle), media_type="video/mp2t", headers=_PRIVATE)


@router.get("/jobs/{job_id}/review")
async def get_studio_review(job_id: str, db: _Db) -> dict[str, Any]:
    """Load editable cues and the private quiz without the transcript's storage metadata."""
    job = await _job(db, job_id)
    return await asyncio.to_thread(review_data, job)


@router.put("/jobs/{job_id}/review")
async def update_studio_review(job_id: str, body: Review, db: _Db) -> dict[str, Any]:
    """Reject stale edits and save both sidecar references as one database change."""
    job = await _job(db, job_id, lock=True, version=body.version)
    job.title = clean_title(body.title)
    job.sort_order = body.sort_order
    cues = [(cue.start_ms, cue.text) for cue in body.cues]
    await asyncio.to_thread(revise, job, cues, body.checked_questions())
    result = _item(job)
    await db.commit()
    return result


@router.post("/jobs/{job_id}/release")
async def release_studio_job(job_id: str, body: ReleaseBody, db: _Db) -> dict[str, bool]:
    """Publish only after all checks pass and the author still owns the reviewed revision."""
    snapshot = await _job(db, job_id, version=body.version)
    db.expunge(snapshot)
    await db.commit()
    release = await asyncio.to_thread(preflight, snapshot, body.course_status)
    job = await _job(db, job_id, lock=True, version=body.version)
    await release_job(db, job, release)
    await db.commit()
    return {"ok": True}


@router.post("/jobs/{job_id}/{action}")
async def studio_action(
    job_id: str, action: Literal["cover", "retry", "discard"], body: _Version, db: _Db, background: BackgroundTasks
) -> dict[str, bool]:
    """Promote a thumbnail, retry from a checkpoint, or remove a non-live job."""
    job = await _job(db, job_id, lock=True, version=body.version)
    if action == "cover":
        raw, _ = await asyncio.to_thread(read_thumbnail, job)
        await save_course_cover(db, job.course_id, raw, thumbnail_key=job.thumbnail_key)
    elif action == "retry" and job.state == "failed":
        job.state = "queued"
        job.error = ""
        job.version += 1
        await db.commit()
    elif action == "discard" and job.state in {"uploading", "failed", "ready"}:
        await asyncio.to_thread(abort_upload, job)
        background.add_task(clean_discarded, job.course_id, job.id)
        await db.delete(job)
        await db.commit()
    else:
        raise TrainingCenterError("conflict")
    return {"ok": True}
