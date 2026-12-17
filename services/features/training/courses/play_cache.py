"""In-process cache of serialized course steps for live play."""

from __future__ import annotations

from typing import Any

from services.features.training.courses.published import is_published
from services.features.training.courses.repository import get_course
from services.features.training.courses.serialize import serialize_course
from utils.db.session_open import system_rls_session

_CACHE: dict[str, tuple[str, list[dict[str, Any]]]] = {}
_CACHE_MAX = 32


def _stamp(course_id: str, published_at: Any) -> str:
    if published_at is None:
        return f"{course_id}:"
    iso = published_at.isoformat() if hasattr(published_at, "isoformat") else str(published_at)
    return f"{course_id}:{iso}"


def _remember(course_id: str, stamp: str, steps: list[dict[str, Any]]) -> None:
    if len(_CACHE) >= _CACHE_MAX and course_id not in _CACHE:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[course_id] = (stamp, steps)


async def load_serialized_steps(course_id: str) -> list[dict[str, Any]]:
    """Published slides a live lesson plays (hidden ones skipped), cached per publish."""
    async with system_rls_session() as db:
        course = await get_course(db, course_id)
        if course is None or not is_published(course):
            return []
        stamp = _stamp(course.id, course.published_at)
        cached = _CACHE.get(course.id)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        body = serialize_course(course, include_steps=True, published=True)
        steps = [step for step in body.get("steps") or [] if not step.get("hidden")]
        _remember(course.id, stamp, steps)
        return steps
