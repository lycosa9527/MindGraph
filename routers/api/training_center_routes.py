"""Training center: courses, watched time, and the completion PDF.

The literacy exam stays on the certification routes. This router is the course
list and the certificate that waits for both the hours and a passing sitting.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any, Literal, NoReturn

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from models.domain.auth import User
from models.domain.training_center import DEFAULT_SERIAL_PREFIX, STATUS_DRAFT
from routers.api.certification_routes import can_sit_certification, require_certification_manager
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from routers.api.training_center_chat import LessonChatBody, lesson_chat_stream
from routers.api.training_center_studio import router as studio_router
from services.features.certification.numbers import PREFIX_PATTERN
from services.features.training_center.cdn_media import segment_cdn_url
from services.features.training_center.course_cover import MAX_COVER_BYTES
from services.features.training_center.course_edit import CourseMetadata, update_course
from services.features.training_center.credit import PLAYBACK_RATES
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.hls_access import RENDITIONS, iter_hls_body, open_segment_body, segment_name_ok
from services.features.training_center.lesson_quiz import QuizAnswer, lesson_quiz
from services.features.training_center.pdf import TemplateId, certificate_sample
from services.features.training_center.shared_catalog import MAX_LESSONS
from services.features.training_center.store import (
    beat_lesson,
    certificate_pdf,
    certificate_status,
    delete_course,
    delete_lesson,
    ensure_settings,
    lesson_detail,
    lesson_key,
    lesson_playlist,
    lesson_segment_object_key,
    list_history,
    list_program,
    play_lesson,
    read_course_cover,
    replace_chapters,
    save_course,
    save_course_cover,
    save_lesson,
    save_outline,
    save_settings,
)
from services.features.training_center.study import lesson_study, map_destination
from services.features.training_center.validate import (
    MAX_CHAPTERS,
    MAX_DURATION_MS,
    clean_chapters,
    clean_duration_ms,
    clean_label,
    clean_status,
    clean_summary,
    clean_title,
    clean_watch_percent,
)
from services.features.training_center.zgq_outline import OutlineLesson
from utils.auth import get_current_user
from utils.auth.roles import is_expert, is_superadmin
from utils.db.session_open import system_rls_session

_STATUS = {
    "not_found": 404,
    "conflict": 409,
    "session_held": 409,
    "outline_conflict": 409,
    "catalog_unavailable": 503,
    "certificate_unavailable": 503,
    "shared_course": 409,
    "not_ready": 409,
    "no_video": 409,
    "quiz_locked": 403,
    "quiz_changed": 409,
    "quiz_unavailable": 503,
    "transcript_unavailable": 503,
    "stale_map": 409,
    "vod_unconfigured": 409,
    "ahead": 403,
    "bad_cover": 400,
    "cover_failed": 409,
}

_PRIVATE = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_REQUEST_LIMITS = {
    "get_lesson_media": 240,
    "get_certificate_pdf": 10,
    "post_course_cover": 6,
    "post_beat": 120,
    "post_lesson_quiz": 60,
    "post_map_jump": 30,
    "post_chat": 12,
    "post_play": 20,
    "upload_studio_part": 600,
    "studio_thumbnail": 240,
    "studio_preview": 240,
    "studio_lesson_preview": 240,
    "release_studio_job": 12,
}


async def _course_request(request: Request, response: Response, current_user: User = Depends(get_current_user)) -> None:
    """Apply private response defaults and per-account budgets across all lesson IDs."""
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(status_code=403, detail="forbidden")
    response.headers.update(_PRIVATE)
    endpoint = request.scope["route"].name
    default = 90 if request.method == "GET" else 30
    await check_endpoint_rate_limit(
        f"training_center_{endpoint}",
        get_rate_limit_identifier(current_user, request),
        max_requests=_REQUEST_LIMITS.get(endpoint, default),
        window_seconds=60,
    )


router = APIRouter(prefix="/certification/center", tags=["training-center"], dependencies=[Depends(_course_request)])
_SessionId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{8,36}$")]
_Revision = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_Order = Annotated[int, Field(ge=0, le=1000)]


class _CourseInput(BaseModel):
    """Only explicitly declared client fields can enter course mutations."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class CourseBody(_CourseInput):
    """A course shell. Lessons are added on their own."""

    title: str
    summary: str = ""
    status: str = "draft"
    sort_order: _Order = 0


class CoursePatch(CourseBody):
    """Older editors omit the revision; team edits supply the author program snapshot."""

    edit_revision: _Revision | None = None


class OutlineBody(_CourseInput):
    """The complete ordered list of managed lesson metadata from the author program."""

    revision: _Revision
    lessons: list[OutlineLesson] = Field(min_length=1, max_length=MAX_LESSONS)


class LessonBody(_CourseInput):
    """One video inside a course."""

    course_id: str = Field(min_length=1, max_length=36)
    title: str
    vod_media_id: str = Field(default="", max_length=128)
    duration_ms: int = 0
    status: str = "draft"
    sort_order: _Order = 0


class ChapterBody(_CourseInput):
    """One dot on the play line."""

    title: str
    start_ms: int


class ChaptersBody(_CourseInput):
    """The full set of dots. Missing rows are removed."""

    chapters: list[ChapterBody] = Field(max_length=MAX_CHAPTERS)


class CertificateDesign(_CourseInput):
    """Only design fields are editable; the service supplies holder, date and number."""

    certificate_title: str = Field(min_length=1, max_length=80)
    issuer_name: str = Field(min_length=1, max_length=80)
    template_id: TemplateId = "classic"
    serial_prefix: str = Field(default=DEFAULT_SERIAL_PREFIX, max_length=8, pattern=PREFIX_PATTERN)


class SettingsBody(CertificateDesign):
    """Wording on the PDF and the share of each lesson that must be watched."""

    watch_percent: int


class MapJumpBody(_CourseInput):
    """A reference to a specific published map, not an arbitrary playhead."""

    session_id: _SessionId
    revision: _Revision
    node_id: str = Field(min_length=1, max_length=128)


class BeatBody(_CourseInput):
    """Where the playhead is, and which tab is playing."""

    session_id: _SessionId
    position_ms: int = Field(ge=0, le=MAX_DURATION_MS)
    rate_percent: int = 100
    release: bool = False
    seek: bool = False

    @model_validator(mode="after")
    def check_action(self) -> BeatBody:
        """Release and seek are distinct playback transitions."""
        if self.release and self.seek:
            raise ValueError("Choose one playback action")
        if self.rate_percent not in PLAYBACK_RATES:
            raise ValueError("Unsupported playback speed")
        return self


def _raise(error: TrainingCenterError) -> NoReturn:
    raise HTTPException(status_code=_STATUS.get(error.code, 400), detail=error.code) from error


def _author(user: User) -> bool:
    return is_expert(user) or is_superadmin(user)


def _require_sitter(user: User) -> None:
    if not can_sit_certification(user):
        raise HTTPException(status_code=403, detail="forbidden")


def _require_author(user: User = Depends(get_current_user)) -> None:
    if not _author(user):
        raise HTTPException(status_code=403, detail="forbidden")


router.include_router(studio_router, dependencies=[Depends(_require_author)])


@router.get("/program")
async def get_program(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Courses, progress, and the author form for people who may edit them."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        return await list_program(db, int(current_user.id), author=_author(current_user))


@router.post("/lessons/{lesson_id}/quiz")
async def post_lesson_quiz(
    lesson_id: str,
    answer: QuizAnswer | None = None,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """An empty request opens or resumes this learner's quiz. Answers advance one question."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        try:
            return await lesson_quiz(db, int(current_user.id), lesson_id, answer)
        except TrainingCenterError as error:
            _raise(error)


@router.get("/history")
async def get_history(
    limit: Annotated[int, Query(ge=1, le=50)] = 5,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """This learner's latest visible starts, resumes and completions."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        return await list_history(db, int(current_user.id), author=_author(current_user), limit=limit)


@router.get("/settings")
async def get_settings(current_user: User = Depends(get_current_user)) -> SettingsBody:
    """Read the certificate wording and watch threshold outside the course catalog."""
    require_certification_manager(current_user)
    async with system_rls_session() as db:
        return SettingsBody.model_validate(await ensure_settings(db), from_attributes=True)


@router.put("/settings")
async def put_settings(body: SettingsBody, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Certificate title, issuer, and the required watch share."""
    require_certification_manager(current_user)
    try:
        title = clean_label(body.certificate_title)
        issuer = clean_label(body.issuer_name)
        percent = clean_watch_percent(body.watch_percent)
    except TrainingCenterError as error:
        _raise(error)
    async with system_rls_session() as db:
        await save_settings(
            db,
            certificate_title=title,
            issuer_name=issuer,
            watch_percent=percent,
            template_id=body.template_id,
            serial_prefix=body.serial_prefix,
        )
    return {"ok": True}


@router.post("/certificate/preview")
async def post_certificate_preview(
    body: CertificateDesign,
    output: Literal["jpeg", "pdf"] = "jpeg",
    current_user: User = Depends(get_current_user),
) -> Response:
    """Render an unregistered sample without saving settings or issuing a credential."""
    require_certification_manager(current_user)
    try:
        payload = await asyncio.to_thread(
            certificate_sample,
            title=body.certificate_title,
            issuer=body.issuer_name,
            template_id=body.template_id,
            serial_prefix=body.serial_prefix,
            pdf=output == "pdf",
        )
    except TrainingCenterError as error:
        _raise(error)
    media_type = "application/pdf" if output == "pdf" else "image/jpeg"
    return Response(content=payload, media_type=media_type, headers=_PRIVATE)


@router.post("/courses")
async def post_course(body: CourseBody, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Add a draft course. Publishing requires a released, playable lesson."""
    _require_author(current_user)
    try:
        title = clean_title(body.title)
        summary = clean_summary(body.summary)
        status = clean_status(body.status)
        if status != STATUS_DRAFT:
            raise TrainingCenterError("not_ready")
    except TrainingCenterError as error:
        _raise(error)
    async with system_rls_session() as db:
        course_id = await save_course(
            db,
            title=title,
            summary=summary,
            status=status,
            sort_order=body.sort_order,
            course_id=None,
        )
    return {"id": course_id}


@router.patch("/courses/{course_id}")
async def patch_course(
    course_id: str,
    body: CoursePatch,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Rename a course or change whether teachers can see it."""
    _require_author(current_user)
    try:
        title = clean_title(body.title)
        summary = clean_summary(body.summary)
        status = clean_status(body.status)
    except TrainingCenterError as error:
        _raise(error)
    async with system_rls_session() as db:
        try:
            revision = await update_course(
                db, course_id, CourseMetadata(title, summary, status, body.sort_order), edit_revision=body.edit_revision
            )
        except TrainingCenterError as error:
            _raise(error)
    return {"id": course_id, "edit_revision": revision}


@router.put("/courses/{course_id}/outline")
async def put_outline(
    course_id: str, body: OutlineBody, current_user: User = Depends(get_current_user)
) -> dict[str, str]:
    """Share a managed course outline through COS, without publishing media."""
    _require_author(current_user)
    async with system_rls_session() as db:
        try:
            revision = await save_outline(db, course_id, body.revision, body.lessons)
        except TrainingCenterError as error:
            _raise(error)
    return {"revision": revision}


@router.post("/courses/{course_id}/cover")
async def post_course_cover(
    course_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Replace the course cover. The browser does not choose the object key."""
    _require_author(current_user)
    try:
        raw = await file.read(MAX_COVER_BYTES + 1)
    finally:
        await file.close()
    async with system_rls_session() as db:
        try:
            await save_course_cover(db, course_id, raw)
        except TrainingCenterError as error:
            _raise(error)
    return {"ok": True}


@router.get("/courses/{course_id}/cover")
async def get_course_cover(course_id: str, current_user: User = Depends(get_current_user)) -> Response:
    """The cover image. A draft cover is only for someone who can edit courses."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        try:
            raw, media_type = await read_course_cover(db, course_id, author=_author(current_user))
        except TrainingCenterError as error:
            _raise(error)
    return Response(content=raw, media_type=media_type, headers=_PRIVATE)


@router.delete("/courses/{course_id}")
async def remove_course(course_id: str, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Delete a course."""
    _require_author(current_user)
    async with system_rls_session() as db:
        try:
            await delete_course(db, course_id)
        except TrainingCenterError as error:
            _raise(error)
    return {"ok": True}


@router.post("/lessons")
async def post_lesson(body: LessonBody, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Add a lesson. The cloud video id is a catalog row, not a FileId."""
    _require_author(current_user)
    try:
        title = clean_title(body.title)
        status = clean_status(body.status)
        duration = clean_duration_ms(body.duration_ms)
    except TrainingCenterError as error:
        _raise(error)
    async with system_rls_session() as db:
        try:
            lesson_id = await save_lesson(
                db,
                course_id=body.course_id,
                title=title,
                vod_media_id=body.vod_media_id,
                duration_ms=duration,
                status=status,
                sort_order=body.sort_order,
                lesson_id=None,
            )
        except TrainingCenterError as error:
            _raise(error)
    return {"id": lesson_id}


@router.patch("/lessons/{lesson_id}")
async def patch_lesson(
    lesson_id: str,
    body: LessonBody,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Update a lesson."""
    _require_author(current_user)
    try:
        title = clean_title(body.title)
        status = clean_status(body.status)
        duration = clean_duration_ms(body.duration_ms)
    except TrainingCenterError as error:
        _raise(error)
    async with system_rls_session() as db:
        try:
            saved = await save_lesson(
                db,
                course_id=body.course_id,
                title=title,
                vod_media_id=body.vod_media_id,
                duration_ms=duration,
                status=status,
                sort_order=body.sort_order,
                lesson_id=lesson_id,
            )
        except TrainingCenterError as error:
            _raise(error)
    return {"id": saved}


@router.delete("/lessons/{lesson_id}")
async def remove_lesson(lesson_id: str, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Delete a lesson."""
    _require_author(current_user)
    async with system_rls_session() as db:
        try:
            await delete_lesson(db, lesson_id)
        except TrainingCenterError as error:
            _raise(error)
    return {"ok": True}


@router.put("/lessons/{lesson_id}/chapters")
async def put_chapters(
    lesson_id: str,
    body: ChaptersBody,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Replace the chapter dots."""
    _require_author(current_user)
    try:
        chapters = clean_chapters([item.model_dump() for item in body.chapters])
    except TrainingCenterError as error:
        _raise(error)
    async with system_rls_session() as db:
        try:
            await replace_chapters(db, lesson_id, chapters)
        except TrainingCenterError as error:
            _raise(error)
    return {"ok": True}


@router.get("/lessons/{lesson_id}")
async def get_lesson(lesson_id: str, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """One lesson and this teacher's watched range."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        try:
            return await lesson_detail(db, int(current_user.id), lesson_id, author=_author(current_user))
        except TrainingCenterError as error:
            _raise(error)


@router.get("/lessons/{lesson_id}/study")
async def get_study(
    lesson_id: str, response: Response, current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    """Timed captions and optional study map for the visible lesson."""
    _require_sitter(current_user)
    response.headers.update(_PRIVATE)
    try:
        return await lesson_study(lesson_id, author=_author(current_user))
    except TrainingCenterError as error:
        _raise(error)


@router.post("/lessons/{lesson_id}/chat")
async def post_chat(
    lesson_id: str, body: LessonChatBody, request: Request, current_user: User = Depends(get_current_user)
) -> StreamingResponse:
    """Start a learner-initiated MindMate turn in this lesson only."""
    _require_sitter(current_user)
    try:
        response = await lesson_chat_stream(request, current_user, lesson_id, body, author=_author(current_user))
        response.headers.update(_PRIVATE)
        return response
    except TrainingCenterError as error:
        _raise(error)


@router.post("/lessons/{lesson_id}/map-jump")
async def post_map_jump(
    lesson_id: str, body: MapJumpBody, current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    """Move the playback anchor to a validated point without crediting the skipped gap."""
    _require_sitter(current_user)
    author = _author(current_user)
    try:
        target = await map_destination(lesson_id, body.revision, body.node_id, author=author)
        async with system_rls_session() as db:
            return await beat_lesson(
                db,
                int(current_user.id),
                lesson_id,
                author=author,
                session_id=body.session_id,
                position_ms=target,
                release=False,
                seek=True,
                map_target_ms=target,
            )
    except TrainingCenterError as error:
        _raise(error)


@router.get("/lessons/{lesson_id}/media/{asset:path}")
async def get_lesson_media(
    lesson_id: str,
    asset: str,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> Response:
    """Playlist, key, or one segment. The MP4 address never leaves the server.

    A player that already holds a signed address sends ``X-MG-Segment-Source: origin``
    when that fetch fails, and this route then streams the bytes.
    """
    _require_sitter(current_user)
    author = _author(current_user)
    quality, separator, asset = asset.rpartition("/")
    if separator and quality not in RENDITIONS:
        raise HTTPException(status_code=404, detail="not_found")
    if asset == "index.m3u8":
        async with system_rls_session() as db:
            try:
                text = await lesson_playlist(db, lesson_id, author=author, quality=quality)
            except TrainingCenterError as error:
                _raise(error)
        return Response(content=text, media_type="application/vnd.apple.mpegurl", headers=_PRIVATE)
    if asset == "key":
        async with system_rls_session() as db:
            try:
                raw = await lesson_key(db, lesson_id, author=author, quality=quality)
            except TrainingCenterError as error:
                _raise(error)
        return Response(content=raw, media_type="application/octet-stream", headers=_PRIVATE)
    if not segment_name_ok(asset):
        raise HTTPException(status_code=404, detail="not_found")
    async with system_rls_session() as db:
        try:
            object_key = await lesson_segment_object_key(
                db, int(current_user.id), lesson_id, asset, author=author, quality=quality
            )
        except TrainingCenterError as error:
            _raise(error)
    try:
        signed = segment_cdn_url(object_key)
    except ValueError:
        signed = None
    origin_bytes = request.headers.get("x-mg-segment-source", "").strip().lower() == "origin"
    accept = request.headers.get("accept", "")
    if signed and not origin_bytes and "application/json" in accept:
        return JSONResponse({"url": signed}, headers=_PRIVATE)
    if signed and not origin_bytes:
        return RedirectResponse(url=signed, status_code=302, headers=_PRIVATE)
    try:
        handle = await open_segment_body(object_key)
    except TrainingCenterError as error:
        _raise(error)
    return StreamingResponse(iter_hls_body(handle), media_type="video/mp2t", headers=_PRIVATE)


@router.post("/lessons/{lesson_id}/play")
async def post_play(lesson_id: str, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Play token for TCPlayer."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        try:
            return await play_lesson(db, lesson_id, author=_author(current_user))
        except TrainingCenterError as error:
            _raise(error)


@router.post("/lessons/{lesson_id}/beat")
async def post_beat(
    lesson_id: str,
    body: BeatBody,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Report the playhead. Hours move only when the clock agrees."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        try:
            return await beat_lesson(
                db,
                int(current_user.id),
                lesson_id,
                author=_author(current_user),
                session_id=body.session_id,
                position_ms=body.position_ms,
                release=body.release,
                seek=body.seek,
                rate_percent=body.rate_percent,
            )
        except TrainingCenterError as error:
            _raise(error)


@router.get("/certificate")
async def get_certificate(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Whether the hours and the exam are both done."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        return await certificate_status(db, int(current_user.id))


@router.get("/certificate.pdf")
async def get_certificate_pdf(current_user: User = Depends(get_current_user)) -> Response:
    """The certificate file. It is not built until both gates are open."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        try:
            payload = await certificate_pdf(db, int(current_user.id))
        except TrainingCenterError as error:
            _raise(error)
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={**_PRIVATE, "Content-Disposition": "attachment; filename=certificate.pdf"},
    )
