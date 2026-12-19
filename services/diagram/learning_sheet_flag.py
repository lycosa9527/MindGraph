"""Learning-sheet flag on saved diagram specs and library list rows."""

from __future__ import annotations

from typing import Any


def spec_is_learning_sheet(spec: object) -> bool:
    """True when a saved spec is a learning sheet."""
    if not isinstance(spec, dict):
        return False
    return spec.get("is_learning_sheet") is True or spec.get("isLearningSheet") is True


def list_items_missing_learning_sheet_field(items: list[dict[str, Any]]) -> bool:
    """True when a Redis list blob predates is_learning_sheet on list rows."""
    return any(not isinstance(item, dict) or "is_learning_sheet" not in item for item in items)
