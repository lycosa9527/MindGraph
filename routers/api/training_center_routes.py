"""Training center: courses, watched time, and the completion PDF.

The literacy exam stays on the certification routes. This router is the course
list and the certificate that waits for both the hours and a passing sitting.
"""

from __future__ import annotations

from typing import Any, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from models.domain.auth import User
from routers.api.certification_routes import can_author_certification, can_sit_certification
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.store import (
    beat_lesson,
    certificate_pdf,
    certificate_status,
    delete_course,
    delete_lesson,
    lesson_detail,
    list_program,
    play_lesson,
    replace_chapters,
    save_course,
    save_lesson,
    save_settings,
)
from services.features.training_center.validate import (
    clean_chapters,
    clean_duration_ms,
    clean_label,
    clean_position,
    clean_session,
    clean_status,
    clean_summary,
    clean_title,
    clean_watch_percent,
)
from utils.auth import get_current_user
from utils.db.session_open import system_rls_session

router = APIRouter(prefix="/certification/center", tags=["training-center"])

_STATUS = {
    "not_found": 404,
    "session_held": 409,
    "not_ready": 409,
    "no_video": 409,
    "vod_unconfigured": 409,
}


class CourseBody(BaseModel):
    """A course shell. Lessons are added on their own."""

    title: str
    summary: str = ""
    status: str = "draft"
    sort_order: int = 0


class LessonBody(BaseModel):
    """One video inside a course."""

    course_id: str
    title: str
    vod_media_id: str = ""
    duration_ms: int = 0
    status: str = "draft"
    sort_order: int = 0


class ChapterBody(BaseModel):
    """One dot on the play line."""

    title: str
    start_ms: int


class ChaptersBody(BaseModel):
    """The full set of dots. Missing rows are removed."""

    chapters: list[ChapterBody]


class SettingsBody(BaseModel):
    """Wording on the PDF and the share of each lesson that must be watched."""

    certificate_title: str
    issuer_name: str
    watch_percent: int


class BeatBody(BaseModel):
    """Where the playhead is, and which tab is playing."""

    session_id: str
    position_ms: int


def _raise(error: TrainingCenterError) -> NoReturn:
    raise HTTPException(status_code=_STATUS.get(error.code, 400), detail=error.code) from error


def _author(user: User) -> bool:
    return can_author_certification(user)


def _require_sitter(user: User) -> None:
    if not can_sit_certification(user):
        raise HTTPException(status_code=403, detail="forbidden")


def _require_author(user: User) -> None:
    if not _author(user):
        raise HTTPException(status_code=403, detail="forbidden")


@router.get("/program")
async def get_program(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Courses, progress, and the author form for people who may edit them."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        return await list_program(db, int(current_user.id), author=_author(current_user))


@router.put("/settings")
async def put_settings(body: SettingsBody, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Certificate title, issuer, and the required watch share."""
    _require_author(current_user)
    try:
        title = clean_label(body.certificate_title)
        issuer = clean_label(body.issuer_name)
        percent = clean_watch_percent(body.watch_percent)
    except TrainingCenterError as error:
        _raise(error)
    async with system_rls_session() as db:
        await save_settings(db, certificate_title=title, issuer_name=issuer, watch_percent=percent)
    return {"ok": True}


@router.post("/courses")
async def post_course(body: CourseBody, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Add a course."""
    _require_author(current_user)
    try:
        title = clean_title(body.title)
        summary = clean_summary(body.summary)
        status = clean_status(body.status)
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
    body: CourseBody,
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
            saved = await save_course(
                db,
                title=title,
                summary=summary,
                status=status,
                sort_order=body.sort_order,
                course_id=course_id,
            )
        except TrainingCenterError as error:
            _raise(error)
    return {"id": saved}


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
    try:
        session_id = clean_session(body.session_id)
        position_ms = clean_position(body.position_ms)
    except TrainingCenterError as error:
        _raise(error)
    async with system_rls_session() as db:
        try:
            return await beat_lesson(
                db,
                int(current_user.id),
                lesson_id,
                author=_author(current_user),
                session_id=session_id,
                position_ms=position_ms,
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
        headers={"Content-Disposition": "attachment; filename=certificate.pdf"},
    )
