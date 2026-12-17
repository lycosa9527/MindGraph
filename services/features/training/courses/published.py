"""The slides learners see, frozen when the author publishes.

Autosave only edits the draft rows. Classes, glasses, the media pack, the
required tutorial and the avatar menu read this copy until the next publish.
Title, description and cover stay live catalog fields. Assets are never
deleted, so a frozen step can keep pointing at older files.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Optional

from models.domain.training import TrainingCourse, TrainingCourseStep
from services.features.training.courses.slide_style import optional_hidden

_NOT_CONTENT = frozenset({"thumb_id"})


@dataclass(frozen=True)
class FrozenStep:
    """One published slide, shaped like a step row for the serializer."""

    id: str
    position: int
    step_type: str
    payload: dict[str, Any] = field(default_factory=dict)


StepRow = TrainingCourseStep | FrozenStep


def draft_copy(course: TrainingCourse) -> dict[str, Any]:
    """The draft slides, in the shape stored on publish."""
    return {
        "steps": [
            {
                "id": step.id,
                "position": int(step.position),
                "step_type": step.step_type,
                "payload": dict(step.payload or {}),
            }
            for step in sorted(course.steps, key=lambda row: row.position)
        ],
    }


def is_published(course: TrainingCourse) -> bool:
    """True once the author has published at least once."""
    return isinstance(course.published, dict)


def published_steps(course: TrainingCourse, *, playable: bool = False) -> list[FrozenStep]:
    """Published slides in order. ``playable`` drops the hidden ones."""
    copy = course.published if isinstance(course.published, dict) else {}
    raw_steps = copy.get("steps")
    if not isinstance(raw_steps, list):
        return []
    rows: list[FrozenStep] = []
    for raw in raw_steps:
        if not isinstance(raw, dict):
            continue
        payload = raw.get("payload")
        body = dict(payload) if isinstance(payload, dict) else {}
        if playable and optional_hidden(body.get("hidden")):
            continue
        rows.append(
            FrozenStep(
                id=str(raw.get("id") or ""),
                position=int(raw.get("position") or 0),
                step_type=str(raw.get("step_type") or ""),
                payload=body,
            )
        )
    rows.sort(key=lambda row: row.position)
    return rows


def _meaningful(value: Any) -> bool:
    """An absent field and an empty default (None, False, "", [], {}) mean the same slide."""
    if value is None or value is False:
        return False
    return not (isinstance(value, (str, list, dict)) and not value)


def _content(copy: dict[str, Any]) -> list[dict[str, Any]]:
    steps = []
    for raw in copy.get("steps") or []:
        if not isinstance(raw, dict):
            continue
        payload = raw.get("payload")
        body = payload if isinstance(payload, dict) else {}
        steps.append(
            {
                "id": raw.get("id"),
                "step_type": raw.get("step_type"),
                "payload": {
                    key: value for key, value in body.items() if key not in _NOT_CONTENT and _meaningful(value)
                },
            }
        )
    return steps


def has_unpublished_changes(course: TrainingCourse) -> bool:
    """True when learners would see something different from the draft."""
    if not isinstance(course.published, dict):
        return True
    return _content(draft_copy(course)) != _content(course.published)


def publish_course(course: TrainingCourse, now: Optional[datetime] = None) -> None:
    """Freeze the draft as the copy learners see."""
    course.published = draft_copy(course)
    course.published_at = now or datetime.now(UTC)
    course.status = "ready"
