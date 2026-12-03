"""Resolve prev/next across course slides and each slide's guided-reading order.

Every object on a slide shows at once and animates in its own order, so a click only
moves the reading cursor or the slide.
"""

from __future__ import annotations

from typing import Any


def _saved_order(step: dict[str, Any]) -> list[str]:
    """Committed guided-reading node ids. Empty when the slide is not playing one."""
    interact = step.get("interact")
    if not isinstance(interact, dict):
        return []
    if interact.get("mode") != "read" or interact.get("sequence_saved") is not True:
        return []
    raw = interact.get("read_order")
    if not isinstance(raw, list):
        return []
    order: list[str] = []
    for item in raw:
        if isinstance(item, str) and item and item not in order:
            order.append(item)
        if len(order) >= 40:
            break
    return order


def _play_index(step: dict[str, Any], count: int) -> int:
    if count <= 0:
        return 0
    interact = step.get("interact")
    raw = interact.get("play_index") if isinstance(interact, dict) else None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return 0
    return min(count - 1, max(0, int(raw)))


def resolve_play_cursor(
    steps: list[dict[str, Any]],
    index: int,
    live_step: dict[str, Any] | None,
    delta: int,
) -> tuple[int, int | None]:
    """Return (step_index, read_index) after a prev/next click.

    read_index is the guided-reading position when that slide plays an order
    list, and None when the click only moves slides.
    """
    last = max(len(steps) - 1, 0)
    at = min(last, max(0, index))
    live = live_step if isinstance(live_step, dict) else (steps[at] if steps else {})
    if not isinstance(live, dict):
        live = {}
    order = _saved_order(live)
    cursor = _play_index(live, len(order)) if order else 0
    if delta > 0:
        if order and cursor < len(order) - 1:
            return at, cursor + 1
        nxt = min(last, at + 1)
        if nxt == at:
            return at, cursor if order else None
        landing = _saved_order(steps[nxt]) if isinstance(steps[nxt], dict) else []
        return nxt, 0 if landing or order else None
    if order and cursor > 0:
        return at, cursor - 1
    prev = max(0, at - 1)
    if prev == at:
        return at, cursor if order else None
    previous = _saved_order(steps[prev]) if isinstance(steps[prev], dict) else []
    return prev, (len(previous) - 1) if previous else None
