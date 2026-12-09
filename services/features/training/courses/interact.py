"""Course-slide interaction payload: drag-to-build and the interactive diagram type."""

from __future__ import annotations

from typing import Any

from services.features.training.courses.constants import DIAGRAM_FOCUS_TYPES

_MODES = frozenset({"drag"})


def _text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def _blanks(raw: object) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    rows: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        node_id = _text(item.get("node_id"), 80)
        if not node_id:
            continue
        row = {"node_id": node_id, "answer": _text(item.get("answer"), 200)}
        hint = _text(item.get("hint"), 400)
        if hint:
            row["hint"] = hint
        rows.append(row)
        if len(rows) >= 48:
            break
    return rows


def clean_interact_diagram(value: object) -> str | None:
    """A known diagram type for the class exercise, or nothing."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text == "mind_map":
        text = "mindmap"
    if text in DIAGRAM_FOCUS_TYPES:
        return text
    return None


def clean_interact(raw: object) -> dict[str, Any] | None:
    """Drop unknown modes, including retired guided reading. None means no interaction."""
    if not isinstance(raw, dict):
        return None
    mode = raw.get("mode")
    if mode not in _MODES:
        return None
    return {
        "mode": mode,
        "blanks": _blanks(raw.get("blanks")),
        "sequence_saved": raw.get("sequence_saved") is True,
    }
