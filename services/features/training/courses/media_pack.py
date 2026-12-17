"""Media URLs a live class should download before the slides advance."""

from __future__ import annotations

from typing import Any

from services.features.training.roles.catalog import is_training_role_id, packed_role_public_url

_STEP_URLS = ("asset_url", "voice_url", "glasses_voice_url", "music_url", "thumb_url")
_ASSET_PREFIX = "/api/training/assets/"


def collect_media_urls(steps: list[dict[str, Any]], *, first: int = 0) -> list[str]:
    """Unique course-asset URLs, with the current slide's files first."""
    ordered: list[dict[str, Any]] = []
    if 0 <= first < len(steps) and isinstance(steps[first], dict):
        ordered.append(steps[first])
    ordered.extend(step for index, step in enumerate(steps) if index != first and isinstance(step, dict))
    found: list[str] = []
    seen: set[str] = set()
    for step in ordered:
        _collect_step(step, found, seen)
    return found


def _add(value: object, found: list[str], seen: set[str]) -> None:
    if not isinstance(value, str):
        return
    url = value.strip()
    if not url.startswith(_ASSET_PREFIX) or url in seen:
        return
    seen.add(url)
    found.append(url)


def _collect_step(step: dict[str, Any], found: list[str], seen: set[str]) -> None:
    for field in _STEP_URLS:
        _add(step.get(field), found, seen)
    background = step.get("background")
    if isinstance(background, dict):
        _add(background.get("image_url"), found, seen)
    overlays = step.get("overlays")
    if not isinstance(overlays, list):
        return
    for overlay in overlays:
        if not isinstance(overlay, dict):
            continue
        _add(overlay.get("src"), found, seen)
        role = str(overlay.get("role") or overlay.get("glyph") or "").strip()
        if is_training_role_id(role):
            _add(packed_role_public_url(role), found, seen)
