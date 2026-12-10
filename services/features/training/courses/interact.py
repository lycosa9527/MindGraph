"""Course-slide interaction payload: drag-to-build, the interactive diagram, and a vote."""

from __future__ import annotations

from typing import Any

from services.features.training.courses.constants import DIAGRAM_FOCUS_TYPES
from services.features.training.courses.diagram_spec import clean_diagram_spec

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


def _vote_side(raw: object) -> dict[str, Any] | None:
    """One side of a left-versus-right vote: a known diagram and its optional picture."""
    if not isinstance(raw, dict):
        return None
    diagram_type = clean_interact_diagram(raw.get("diagram_type"))
    if diagram_type is None:
        return None
    side: dict[str, Any] = {"diagram_type": diagram_type}
    spec = clean_diagram_spec(raw.get("diagram_spec"))
    if spec is not None:
        side["diagram_spec"] = spec
    return side


def clean_vote(raw: object) -> dict[str, Any] | None:
    """Two diagrams the class compares. None means the slide has no vote."""
    if not isinstance(raw, dict):
        return None
    left = _vote_side(raw.get("left"))
    right = _vote_side(raw.get("right"))
    if left is None or right is None:
        return None
    return {"left": left, "right": right}
