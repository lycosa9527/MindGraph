"""Serialize training courses for API and Redis snapshots."""

from __future__ import annotations

from typing import Any, Optional, Sequence

from models.domain.training import TrainingCourse, TrainingCourseAsset
from services.features.training.courses.constants import (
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
    optional_slide_layout,
    optional_voice_line,
)
from services.features.training.courses.interact import clean_interact_diagram, clean_vote
from services.features.training.courses.published import StepRow, has_unpublished_changes, published_steps
from services.features.training.courses.slide_style import (
    background_with_url,
    optional_hidden,
    snapshot_background,
)
from services.features.training.storage.keys import training_public_asset_url


def localized_text(value: Any, locale: str) -> str:
    """Read a bilingual JSON field."""
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        return ""
    preferred = "zh" if locale.startswith("zh") else "en"
    fallback = "en" if preferred == "zh" else "zh"
    text = value.get(preferred) or value.get(fallback) or ""
    return str(text)


def asset_url(asset: Optional[TrainingCourseAsset]) -> Optional[str]:
    """App-relative URL for a stored asset."""
    if asset is None or not asset.logical_key:
        return None
    try:
        return training_public_asset_url(asset.logical_key)
    except ValueError:
        return None


def step_navigation_fields(step_type: str, payload: dict[str, Any]) -> tuple[str | None, bool]:
    """Default page_key / pull_users for legacy canvas steps."""
    raw_key = payload.get("page_key")
    page_key = str(raw_key).strip() if raw_key else None
    if not page_key and step_type == "canvas":
        page_key = "canvas"
    pull_users = payload.get("pull_users")
    if pull_users is None:
        pull_users = step_type == "canvas"
    return page_key, bool(pull_users)


def step_preview_url(
    step_type: str,
    asset: Optional[TrainingCourseAsset],
    thumb: Optional[TrainingCourseAsset],
) -> Optional[str]:
    """Filmstrip preview: dedicated thumb, else the slide/video file."""
    preview = asset_url(thumb)
    if preview is None and step_type in {"slide", "video"}:
        return asset_url(asset)
    return preview


def overlays_with_asset_urls(
    overlays: object,
    assets_by_id: dict[str, TrainingCourseAsset],
) -> list[Any]:
    """Fill a custom mascot's playback URL from its stored asset id."""
    if not isinstance(overlays, list):
        return []
    rows: list[Any] = []
    for item in overlays:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        tidy_overlay(row)
        asset_id = row.get("asset_id")
        if asset_id:
            row["src"] = asset_url(assets_by_id.get(str(asset_id)))
        rows.append(row)
    return rows


def serialize_step(
    step: StepRow,
    assets_by_id: dict[str, TrainingCourseAsset],
) -> dict[str, Any]:
    """One step for builder GET or play snapshot."""
    payload = dict(step.payload or {})
    asset_id = payload.get("asset_id")
    asset = assets_by_id.get(str(asset_id)) if asset_id else None
    thumb_id = payload.get("thumb_id")
    thumb = assets_by_id.get(str(thumb_id)) if thumb_id else None
    voice_id = payload.get("voice_asset_id")
    voice = assets_by_id.get(str(voice_id)) if voice_id else None
    glasses_voice_id = payload.get("glasses_voice_asset_id")
    glasses_voice = assets_by_id.get(str(glasses_voice_id)) if glasses_voice_id else None
    music_id = payload.get("music_asset_id")
    music = assets_by_id.get(str(music_id)) if music_id else None
    page_key, pull_users = step_navigation_fields(step.step_type, payload)
    return {
        "id": step.id,
        "position": step.position,
        "type": step.step_type,
        "diagram_type": payload.get("diagram_type"),
        "layout": optional_slide_layout(payload.get("layout")),
        "diagram_box": clean_diagram_box(payload.get("diagram_box")),
        "full_canvas": bool(payload.get("full_canvas")),
        "hidden": optional_hidden(payload.get("hidden")),
        "background": background_with_url(
            payload.get("background"),
            lambda key: asset_url(assets_by_id.get(key)),
        ),
        "topic_options": payload.get("topic_options") or [],
        "asset_id": asset_id,
        "asset_url": asset_url(asset),
        "voice_asset_id": voice_id,
        "voice_url": asset_url(voice),
        "voice_line": optional_voice_line(payload.get("voice_line")),
        "voice_rate": optional_glasses_rate(payload.get("voice_rate")),
        "voice_name": optional_course_voice(payload.get("voice_name")),
        "voice_subtitle": clean_subtitle(payload.get("voice_subtitle")),
        "glasses_voice_asset_id": glasses_voice_id,
        "glasses_voice_url": asset_url(glasses_voice),
        "music_asset_id": music_id,
        "music_url": asset_url(music),
        "thumb_id": thumb_id,
        "thumb_url": step_preview_url(step.step_type, asset, thumb),
        "overlays": overlays_with_asset_urls(payload.get("overlays"), assets_by_id),
        "page_key": page_key,
        "pull_users": bool(pull_users),
        "mandatory": bool(payload.get("mandatory")),
        "always_play": bool(payload.get("always_play")),
        "vod_media_id": payload.get("vod_media_id"),
        "vod_autoplay": bool(payload.get("vod_autoplay")),
        "vod_width": payload.get("vod_width"),
        "vod_height": payload.get("vod_height"),
        "mindmap_canvas_mode": normalize_mindmap_canvas_mode(payload.get("mindmap_canvas_mode")),
        "modal_key": payload.get("modal_key"),
        "focus_key": payload.get("focus_key"),
        "notes": str(payload.get("notes") or ""),
        "glasses_line": optional_glasses_line(payload.get("glasses_line")),
        "subtitle": clean_subtitle(payload.get("subtitle")),
        "glasses_reveal": optional_glasses_reveal(payload.get("glasses_reveal")),
        "glasses_qr": optional_glasses_qr(payload.get("glasses_qr")),
        "glasses_pace": optional_glasses_pace(payload.get("glasses_pace")),
        "glasses_rate": optional_glasses_rate(payload.get("glasses_rate")),
        "glasses_voice_name": optional_course_voice(payload.get("glasses_voice_name")),
        "transition": clean_transition(payload.get("transition")),
        "anim_advance": optional_anim_advance(payload.get("anim_advance")),
        "node_anims": clean_node_anims(payload.get("node_anims")),
        "interact": payload.get("interact"),
        "interact_diagram": clean_interact_diagram(payload.get("interact_diagram")),
        "vote": clean_vote(payload.get("vote")),
        "diagram_spec": payload.get("diagram_spec"),
    }


def serialize_course(
    course: TrainingCourse,
    *,
    locale: str = "zh",
    include_steps: bool = True,
    published: bool = False,
    notes: bool = True,
) -> dict[str, Any]:
    """Course card or editor payload. ``published`` reads the slides learners see.

    ``notes`` False drops the speaker notes from a course shown to learners on their own.
    """
    assets_by_id = {asset.id: asset for asset in course.assets}
    cover = None
    if course.cover_asset_id:
        cover = assets_by_id.get(course.cover_asset_id)
    steps: Sequence[StepRow] = published_steps(course) if published else course.steps
    body: dict[str, Any] = {
        "id": course.id,
        "title": localized_text(course.title, locale),
        "title_i18n": course.title or {},
        "description": localized_text(course.description, locale),
        "description_i18n": course.description or {},
        "status": course.status,
        "is_system": bool(course.is_system),
        "cover_url": asset_url(cover),
        "updated_at": course.updated_at.isoformat() if course.updated_at else None,
        "published_at": course.published_at.isoformat() if course.published_at else None,
    }
    if not published:
        body["unpublished_changes"] = has_unpublished_changes(course)
        body["draft_version"] = int(course.draft_version or 0)
    if include_steps:
        body["steps"] = [serialize_step(step, assets_by_id) for step in steps]
        if not notes:
            for row in body["steps"]:
                row["notes"] = ""
    else:
        first = steps[0] if steps else None
        body["first_step"] = serialize_step(first, assets_by_id) if first else None
    return body


def snapshot_step_payload(step_body: dict[str, Any]) -> dict[str, Any]:
    """Compact step stored on the Redis session."""
    return {
        "position": step_body.get("position"),
        "type": step_body.get("type"),
        "diagram_type": step_body.get("diagram_type"),
        "layout": optional_slide_layout(step_body.get("layout")),
        "diagram_box": clean_diagram_box(step_body.get("diagram_box")),
        "full_canvas": bool(step_body.get("full_canvas")),
        "background": snapshot_background(step_body.get("background")),
        "topic_options": step_body.get("topic_options") or [],
        "asset_url": step_body.get("asset_url"),
        "voice_url": step_body.get("voice_url"),
        "music_url": step_body.get("music_url"),
        "overlays": step_body.get("overlays") or [],
        "page_key": step_body.get("page_key"),
        "pull_users": bool(step_body.get("pull_users")),
        "mandatory": bool(step_body.get("mandatory")),
        "always_play": bool(step_body.get("always_play")),
        "vod_media_id": step_body.get("vod_media_id"),
        "vod_autoplay": bool(step_body.get("vod_autoplay")),
        "vod_width": step_body.get("vod_width"),
        "vod_height": step_body.get("vod_height"),
        "mindmap_canvas_mode": normalize_mindmap_canvas_mode(step_body.get("mindmap_canvas_mode")),
        "modal_key": step_body.get("modal_key"),
        "focus_key": step_body.get("focus_key"),
        "glasses_line": optional_glasses_line(step_body.get("glasses_line")),
        "subtitle": clean_subtitle(step_body.get("subtitle")),
        "glasses_reveal": optional_glasses_reveal(step_body.get("glasses_reveal")),
        "glasses_qr": optional_glasses_qr(step_body.get("glasses_qr")),
        "glasses_pace": optional_glasses_pace(step_body.get("glasses_pace")),
        "glasses_rate": optional_glasses_rate(step_body.get("glasses_rate")),
        "transition": clean_transition(step_body.get("transition")),
        "anim_advance": optional_anim_advance(step_body.get("anim_advance")),
        "node_anims": clean_node_anims(step_body.get("node_anims")),
        "interact": step_body.get("interact"),
        "interact_diagram": clean_interact_diagram(step_body.get("interact_diagram")),
        "vote": clean_vote(step_body.get("vote")),
        "diagram_spec": step_body.get("diagram_spec"),
    }
