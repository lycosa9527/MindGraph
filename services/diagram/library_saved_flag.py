"""Library membership flag on saved diagram list rows."""

from __future__ import annotations

from typing import Any


def list_items_missing_library_saved_field(items: list[dict[str, Any]]) -> bool:
    """True when a Redis list blob predates library_saved_at on list rows."""
    return any(not isinstance(item, dict) or "library_saved_at" not in item for item in items)
