"""Training course CRUD for Course Builder."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from models.domain.auth import User
from services.features.dashscope_tts import get_tts_service
from services.features.media_usage import (
    assert_media_usage_budget,
    settle_media_usage,
    tts_proxy_tokens,
)
from services.features.training.courses.constants import course_voice_id
from services.features.training.courses.cover_image import generate_course_cover_png
from services.features.training.courses.published import is_published, publish_course
from services.features.training.courses.repository import (
    add_asset,
    create_course,
    delete_course,
    get_course,
    list_courses,
    save_course,
)
from services.features.training.courses.seed import ensure_double_bubble_seed_once
from services.features.training.courses.serialize import serialize_course
from services.features.training.session_store import course_in_live_session
from services.features.training.storage.backend import delete_course_folder, put_bytes
from services.features.training.storage.keys import build_object_key, training_public_asset_url
from services.features.user_dropdown.store import menu_label_for_course, set_course_menu_label
from services.features.training.permissions import (
    can_delete_training_course,
    can_edit_training_course,
    can_lead_any_training,
    can_rename_training_course,
    course_title_changed,
)
from services.features.training.training_logger import (
    bilingual_label,
    log_training,
    step_type_summary,
)
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, LLM_CALL_FAILURES
from utils.auth import get_current_user
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

router = APIRouter()


class CourseMenuBody(BaseModel):
    """Name shown in the user avatar menu. Blank hides the course."""

    label: str = Field(default="", max_length=40)


class VoiceoverBody(BaseModel):
    """Line to speak, which DashScope voice reads it, and how fast."""

    text: str = Field(min_length=1, max_length=400)
    rate: float = Field(default=1.0, ge=0.6, le=1.6)
    voice: str = Field(default="Cherry", max_length=40)


class CoverBody(BaseModel):
    """Course whose cover to paint, plus the title and description for the prompt."""

    course_id: str = Field(min_length=36, max_length=36)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class CourseWriteBody(BaseModel):
    """Create or update a course."""

    title: Any = None
    description: Any = None
    steps: Optional[list[dict[str, Any]]] = None
    draft_version: Optional[int] = None


def _require_lead(user: User) -> None:
    if not can_lead_any_training(user):
        raise HTTPException(status_code=403, detail="Training author access required")


def _require_author(user: User) -> None:
    if not can_edit_training_course(user):
        raise HTTPException(status_code=403, detail="Training author access required")


def _locale_from_user(user: User) -> str:
    lang = getattr(user, "preferred_language", None) or "zh"
    return str(lang)


@router.get("/courses")
async def list_training_courses(
    locale: str = Query(default=""),
    current_user: User = Depends(get_current_user),
):
    """Landing + builder catalog."""
    _require_lead(current_user)
    lang = locale or _locale_from_user(current_user)
    async with system_rls_session() as db:
        await ensure_double_bubble_seed_once(db)
        await db.commit()
        rows = await list_courses(db)
        return {"items": [serialize_course(row, locale=lang, include_steps=False) for row in rows]}


@router.post("/courses")
async def create_training_course(
    body: CourseWriteBody,
    current_user: User = Depends(get_current_user),
):
    """Create a draft course."""
    _require_author(current_user)
    title = body.title if body.title is not None else {"zh": "未命名课程", "en": "Untitled course"}
    description = body.description if body.description is not None else {"zh": "", "en": ""}
    async with system_rls_session() as db:
        course = await create_course(
            db,
            owner_id=int(current_user.id),
            title={"zh": "", "en": ""},
            description={"zh": "", "en": ""},
        )
        course = await save_course(
            db,
            course,
            title=title,
            description=description,
            locale=_locale_from_user(current_user),
        )
        await db.commit()
        await db.refresh(course)
        loaded = await get_course(db, course.id)
    saved = loaded or course
    log_training(
        logger,
        "course_created",
        actor_id=int(current_user.id),
        course_id=saved.id,
        owner_id=int(current_user.id),
        title=bilingual_label(saved.title),
        status=saved.status,
    )
    return serialize_course(saved, locale=_locale_from_user(current_user))


@router.get("/courses/{course_id}")
async def get_training_course(
    course_id: str,
    view: str = Query(default="", max_length=20),
    current_user: User = Depends(get_current_user),
):
    """Draft for the builder; ``view=published`` is what a class would play."""
    _require_lead(current_user)
    published = view == "published"
    async with system_rls_session() as db:
        course = await get_course(db, course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found")
        if published and not is_published(course):
            raise HTTPException(status_code=409, detail="Course is not published")
        body = serialize_course(course, locale=_locale_from_user(current_user), published=published)
        body["menu_label"] = await menu_label_for_course(db, course.id)
    return body


@router.post("/courses/{course_id}/publish")
async def publish_training_course(
    course_id: str,
    current_user: User = Depends(get_current_user),
):
    """Freeze the saved draft as the slides classes and learners play."""
    _require_author(current_user)
    async with system_rls_session() as db:
        course = await get_course(db, course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found")
        if not course.steps:
            raise HTTPException(status_code=400, detail="Course has no slides")
        publish_course(course)
        await db.commit()
        loaded = await get_course(db, course_id)
    saved = loaded or course
    log_training(
        logger,
        "course_published",
        actor_id=int(current_user.id),
        course_id=saved.id,
        title=bilingual_label(saved.title),
        steps=len(saved.steps),
    )
    return serialize_course(saved, locale=_locale_from_user(current_user))


@router.put("/courses/{course_id}/menu")
async def update_training_course_menu(
    course_id: str,
    body: CourseMenuBody,
    current_user: User = Depends(get_current_user),
):
    """Link this course into the user avatar menu under the given name."""
    _require_author(current_user)
    async with system_rls_session() as db:
        try:
            label = await set_course_menu_label(db, course_id, body.label)
            await db.commit()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"label": label}


@router.put("/courses/{course_id}")
async def update_training_course(
    course_id: str,
    body: CourseWriteBody,
    current_user: User = Depends(get_current_user),
):
    """Save the draft title and steps. Learners keep the published copy."""
    _require_author(current_user)
    async with system_rls_session() as db:
        course = await get_course(db, course_id, lock=True)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found")
        if body.draft_version is not None and body.draft_version != int(course.draft_version or 0):
            raise HTTPException(status_code=409, detail="draft_conflict")
        if course_title_changed(course, body.title) and not can_rename_training_course(current_user):
            raise HTTPException(status_code=403, detail="Only a superadmin may rename this course")
        try:
            await save_course(
                db,
                course,
                title=body.title,
                description=body.description,
                steps=body.steps,
                locale=_locale_from_user(current_user),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await db.commit()
        loaded = await get_course(db, course_id)
    saved = loaded or course
    log_training(
        logger,
        "course_saved",
        actor_id=int(current_user.id),
        course_id=saved.id,
        title=bilingual_label(saved.title),
        status=saved.status,
        steps=step_type_summary(body.steps),
        system=bool(saved.is_system),
    )
    return serialize_course(saved, locale=_locale_from_user(current_user))


@router.delete("/courses/{course_id}")
async def remove_training_course(
    course_id: str,
    current_user: User = Depends(get_current_user),
):
    """Delete a non-system course and its COS folder."""
    _require_author(current_user)
    async with system_rls_session() as db:
        course = await get_course(db, course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found")
        if not can_delete_training_course(current_user, course):
            detail = (
                "System courses cannot be deleted" if course.is_system else "Only a superadmin may delete this course"
            )
            raise HTTPException(status_code=403, detail=detail)
        if await course_in_live_session(course_id):
            raise HTTPException(status_code=409, detail="course_in_session")
        title = bilingual_label(course.title)
        await delete_course(db, course)
        await db.commit()
    await delete_course_folder(course_id)
    log_training(
        logger,
        "course_deleted",
        actor_id=int(current_user.id),
        course_id=course_id,
        title=title,
    )
    return {"ok": True}


@router.post("/voiceover")
async def synthesize_course_voiceover(
    body: VoiceoverBody,
    current_user: User = Depends(get_current_user),
):
    """MP3 of the slide line, spoken by the chosen DashScope voice."""
    _require_author(current_user)
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Empty text")
    found = course_voice_id(body.voice)
    if found is None:
        raise HTTPException(status_code=400, detail="Unknown voice")
    tts = get_tts_service()
    if not tts.is_available():
        raise HTTPException(status_code=503, detail="TTS unavailable")
    await assert_media_usage_budget(current_user, "course_voiceover")
    try:
        audio = await tts.synthesize_text(text, voice=found, rate=round(body.rate, 2))
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("course voiceover failed: %s", exc)
        raise HTTPException(status_code=502, detail="TTS synthesis failed") from exc
    if not audio:
        raise HTTPException(status_code=502, detail="TTS returned no audio")
    await settle_media_usage(
        user_id=int(current_user.id),
        organization_id=getattr(current_user, "organization_id", None),
        request_type="course_voiceover",
        model_alias="qwen3-tts-flash-realtime",
        usage_data=tts_proxy_tokens(len(text)),
        endpoint_path="/api/training/voiceover",
        response_time=0.0,
        bill_coins=True,
    )
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/cover")
async def generate_course_cover(
    body: CoverBody,
    current_user: User = Depends(get_current_user),
):
    """Paint a cover and store it with the other course files (COS, or local on dev)."""
    _require_author(current_user)
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Empty title")
    async with system_rls_session() as db:
        course = await get_course(db, body.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    try:
        png = await generate_course_cover_png(title, body.description.strip())
    except LLM_CALL_FAILURES as exc:
        logger.warning("course cover failed: %s", exc)
        raise HTTPException(status_code=502, detail="Cover generation failed") from exc
    if not png:
        raise HTTPException(status_code=502, detail="Cover generation returned no image")
    asset_id = str(uuid.uuid4())
    try:
        logical_key = build_object_key(course.id, "cover", asset_id, ".png")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid course id") from exc
    try:
        await put_bytes(logical_key, png, content_type="image/png")
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("course cover storage failed: %s", exc)
        raise HTTPException(status_code=502, detail="Cover storage failed") from exc
    async with system_rls_session() as db:
        course = await get_course(db, body.course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found")
        asset = await add_asset(
            db,
            course,
            asset_id=asset_id,
            role="cover",
            logical_key=logical_key,
            mime="image/png",
            bytes_size=len(png),
        )
        await db.commit()
    return {
        "id": asset.id,
        "url": training_public_asset_url(logical_key),
    }
