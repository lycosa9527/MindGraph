"""Resolve prev/next across course slides.

Every object on a slide shows at once and animates in its own order, so a click only
moves the slide. Hidden slides are skipped, as in the builder's slide show.
"""

from __future__ import annotations

from typing import Any


def resolve_play_cursor(steps: list[dict[str, Any]], index: int, delta: int) -> int:
    """Return the slide index a prev/next click lands on, or the same one at either end."""
    if not steps:
        return 0
    at = min(len(steps) - 1, max(0, index))
    if not delta:
        return at
    step = 1 if delta > 0 else -1
    probe = at + step
    while 0 <= probe < len(steps):
        row = steps[probe]
        if not (isinstance(row, dict) and row.get("hidden")):
            return probe
        probe += step
    return at


def live_step_index(steps: list[dict[str, Any]], session: dict[str, Any]) -> int:
    """Where the class is now. A republish can move the slide, so its id wins over the stored index."""
    step_id = session.get("step_id")
    if step_id:
        for index, step in enumerate(steps):
            if isinstance(step, dict) and step.get("id") == step_id:
                return index
    return min(int(session.get("step_index") or 0), max(0, len(steps) - 1))
