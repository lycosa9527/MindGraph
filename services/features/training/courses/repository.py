"""Training course persistence helpers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models.domain.training import (
    TrainingCourse,
    TrainingCourseAsset,
    TrainingCourseStep,
    generate_training_uuid,
)
from services.features.training.courses.constants import (
    FOCUS_KEYS,
    MODAL_KEYS,
    PAGE_KEYS,
    STEP_TYPES,
    clean_diagram_box,
    clean_node_anims,
    tidy_overlay,
    clean_subtitle,
    clean_transition,
    normalize_mindmap_canvas_mode,
    optional_anim_advance,
    optional_course_voice,
    optional_glasses_line,
    optional_glasses_pace,
    optional_glasses_qr,
    optional_glasses_rate,
    optional_glasses_reveal,
    optional_notes,
    optional_slide_layout,
    optional_step_key,
    optional_vod_span,
    optional_voice_line,
)
from services.features.training.courses.diagram_spec import clean_diagram_spec
from services.features.training.courses.interact import clean_interact, clean_interact_diagram, clean_vote
from services.features.training.courses.slide_style import clean_slide_background, optional_hidden


async def list_courses(db: AsyncSession) -> list[TrainingCourse]:
    """All courses, system first then recently updated."""
    result = await db.execute(
        select(TrainingCourse)
        .options(selectinload(TrainingCourse.steps), selectinload(TrainingCourse.assets))
        .order_by(TrainingCourse.is_system.desc(), TrainingCourse.updated_at.desc())
    )
    return list(result.scalars().unique().all())


async def get_course(db: AsyncSession, course_id: str, *, lock: bool = False) -> Optional[TrainingCourse]:
    """Load one course with steps and assets. ``lock`` holds the row until the transaction ends."""
    stmt = (
        select(TrainingCourse)
        .where(TrainingCourse.id == course_id)
        .options(selectinload(TrainingCourse.steps), selectinload(TrainingCourse.assets))
    )
    if lock:
        stmt = stmt.with_for_update(of=TrainingCourse)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def create_course(
    db: AsyncSession,
    *,
    owner_id: Optional[int],
    title: dict[str, str],
    description: dict[str, str],
) -> TrainingCourse:
    """Insert a draft course."""
    course = TrainingCourse(
        owner_id=owner_id,
        title=title,
        description=description,
        status="draft",
        is_system=False,
    )
    db.add(course)
    await db.flush()
    return course


def merge_bilingual(value: Any, current: Optional[dict[str, Any]], locale: str) -> dict[str, str]:
    """Write the languages given; a plain string is the editor's own language.

    The other language follows only while it is empty or still a copy of this one,
    so editing in one language never wipes the other.
    """
    stored = current or {}
    base = {lang: str(stored.get(lang) or "").strip() for lang in ("zh", "en")}
    if isinstance(value, dict):
        given = {lang: str(value.get(lang) or "").strip() for lang in ("zh", "en") if lang in value}
    elif isinstance(value, str):
        given = {"zh" if locale.startswith("zh") else "en": value.strip()}
    else:
        given = {}
    given = {lang: text for lang, text in given.items() if text}
    merged = dict(base)
    for lang, text in given.items():
        other = "en" if lang == "zh" else "zh"
        if other not in given and (not base[other] or base[other] == base[lang]):
            merged[other] = text
        merged[lang] = text
    return merged


async def save_course(
    db: AsyncSession,
    course: TrainingCourse,
    *,
    title: Any = None,
    description: Any = None,
    steps: Optional[list[dict[str, Any]]] = None,
    locale: str = "zh",
) -> TrainingCourse:
    """Update the draft title/description and optionally replace steps.

    A plain-string title or description is written in ``locale``, the editor's language.
    """
    if title is not None:
        course.title = merge_bilingual(title, course.title, locale)
    if description is not None:
        course.description = merge_bilingual(description, course.description, locale)
    if steps is not None:
        await _replace_steps(db, course, steps)
    if title is not None or description is not None or steps is not None:
        course.draft_version = int(course.draft_version or 0) + 1
    course.updated_at = datetime.now(UTC)
    await db.flush()
    return course


def _stable_step_id(raw: dict[str, Any], taken: set[str]) -> str:
    candidate = str(raw.get("id") or "").strip()
    try:
        parsed = str(uuid.UUID(candidate))
    except ValueError:
        parsed = generate_training_uuid()
    if parsed in taken:
        return generate_training_uuid()
    return parsed


def _optional_vod_media_id(raw: dict[str, Any]) -> Optional[str]:
    value = str(raw.get("vod_media_id") or "").strip()
    if not value:
        return None
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise ValueError("Invalid vod_media_id") from exc


def _optional_asset_id(raw: dict[str, Any], field: str) -> Optional[str]:
    value = str(raw.get(field) or "").strip()
    if not value:
        return None
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise ValueError(f"Invalid {field}") from exc


def _clean_overlays(raw: object) -> list[Any]:
    """Drop playback URLs and retired click steps. A custom mascot keeps its asset id."""
    if not isinstance(raw, list):
        return []
    cleaned: list[Any] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        row.pop("src", None)
        row.pop("step", None)
        tidy_overlay(row)
        asset_id = row.get("asset_id")
        if asset_id:
            row["asset_id"] = _optional_asset_id({"asset_id": asset_id}, "asset_id")
        cleaned.append(row)
    return cleaned


def _step_payload(raw: dict[str, Any]) -> dict[str, Any]:
    page_key = raw.get("page_key")
    if isinstance(page_key, str):
        page_key = page_key.strip() or None
    if page_key is not None and str(page_key) not in PAGE_KEYS:
        raise ValueError(f"Invalid page_key: {page_key}")
    canvas_mode = normalize_mindmap_canvas_mode(raw.get("mindmap_canvas_mode"))
    return {
        "diagram_type": raw.get("diagram_type"),
        "layout": optional_slide_layout(raw.get("layout")),
        "diagram_box": clean_diagram_box(raw.get("diagram_box")),
        "full_canvas": bool(raw.get("full_canvas")),
        "hidden": optional_hidden(raw.get("hidden")),
        "background": clean_slide_background(raw.get("background")),
        "topic_options": raw.get("topic_options") or [],
        "asset_id": raw.get("asset_id"),
        "thumb_id": raw.get("thumb_id"),
        "voice_asset_id": _optional_asset_id(raw, "voice_asset_id"),
        "voice_line": optional_voice_line(raw.get("voice_line")),
        "voice_rate": optional_glasses_rate(raw.get("voice_rate")),
        "voice_name": optional_course_voice(raw.get("voice_name")),
        "voice_subtitle": clean_subtitle(raw.get("voice_subtitle")),
        "glasses_voice_asset_id": _optional_asset_id(raw, "glasses_voice_asset_id"),
        "music_asset_id": _optional_asset_id(raw, "music_asset_id"),
        "overlays": _clean_overlays(raw.get("overlays")),
        "page_key": page_key,
        "pull_users": bool(raw.get("pull_users")),
        "mandatory": bool(raw.get("mandatory")),
        "always_play": bool(raw.get("always_play")),
        "vod_media_id": _optional_vod_media_id(raw),
        "vod_autoplay": bool(raw.get("vod_autoplay")),
        "vod_width": optional_vod_span(raw.get("vod_width"), "vod_width"),
        "vod_height": optional_vod_span(raw.get("vod_height"), "vod_height"),
        "mindmap_canvas_mode": canvas_mode,
        "modal_key": optional_step_key(raw.get("modal_key"), MODAL_KEYS, "modal_key"),
        "focus_key": optional_step_key(raw.get("focus_key"), FOCUS_KEYS, "focus_key"),
        "notes": optional_notes(raw.get("notes")),
        "glasses_line": optional_glasses_line(raw.get("glasses_line")),
        "subtitle": clean_subtitle(raw.get("subtitle")),
        "glasses_reveal": optional_glasses_reveal(raw.get("glasses_reveal")),
        "glasses_qr": optional_glasses_qr(raw.get("glasses_qr")),
        "glasses_pace": optional_glasses_pace(raw.get("glasses_pace")),
        "glasses_rate": optional_glasses_rate(raw.get("glasses_rate")),
        "glasses_voice_name": optional_course_voice(raw.get("glasses_voice_name")),
        "transition": clean_transition(raw.get("transition")),
        "anim_advance": optional_anim_advance(raw.get("anim_advance")),
        "node_anims": clean_node_anims(raw.get("node_anims")),
        "interact": clean_interact(raw.get("interact")),
        "interact_diagram": clean_interact_diagram(raw.get("interact_diagram")),
        "vote": clean_vote(raw.get("vote")),
        "diagram_spec": clean_diagram_spec(raw.get("diagram_spec")),
    }


async def _replace_steps(
    db: AsyncSession,
    course: TrainingCourse,
    steps: list[dict[str, Any]],
) -> None:
    existing = {row.id: row for row in list(course.steps)}
    kept: list[TrainingCourseStep] = []
    taken: set[str] = set()
    for index, raw in enumerate(steps):
        step_type = str(raw.get("type") or raw.get("step_type") or "")
        if step_type not in STEP_TYPES:
            raise ValueError(f"Invalid step type: {step_type}")
        step_id = _stable_step_id(raw, taken)
        taken.add(step_id)
        payload = _step_payload(raw)
        row = existing.get(step_id)
        if row is None:
            row = TrainingCourseStep(
                id=step_id,
                course_id=course.id,
                position=index,
                step_type=step_type,
                payload=payload,
            )
        else:
            row.position = index
            row.step_type = step_type
            row.payload = payload
        kept.append(row)
    keep_ids = {row.id for row in kept}
    for row in list(course.steps):
        if row.id not in keep_ids:
            course.steps.remove(row)
    await db.flush()
    by_id = {row.id: row for row in course.steps}
    for row in kept:
        if row.id not in by_id:
            course.steps.append(row)
    await db.flush()


async def add_asset(
    db: AsyncSession,
    course: TrainingCourse,
    *,
    asset_id: str,
    role: str,
    logical_key: str,
    mime: str,
    bytes_size: int,
) -> TrainingCourseAsset:
    """Bind a completed upload to the course."""
    existing = next((row for row in course.assets if row.id == asset_id), None)
    if existing is not None:
        existing.logical_key = logical_key
        existing.mime = mime
        existing.bytes_size = bytes_size
        existing.role = role
        asset = existing
    else:
        asset = TrainingCourseAsset(
            id=asset_id,
            course_id=course.id,
            role=role,
            logical_key=logical_key,
            mime=mime,
            bytes_size=bytes_size,
        )
        db.add(asset)
        course.assets.append(asset)
    if role == "cover":
        course.cover_asset_id = asset.id
    course.updated_at = datetime.now(UTC)
    await db.flush()
    return asset


async def delete_course(db: AsyncSession, course: TrainingCourse) -> None:
    """Remove course rows. The caller drops the COS folder once the delete is committed."""
    await db.delete(course)
    await db.flush()
