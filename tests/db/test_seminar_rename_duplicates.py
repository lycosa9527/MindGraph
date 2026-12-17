"""rev_0159 drops an empty seminar copy before renaming collab indexes."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "rev_0159_mindmate_seminar_rename.py"
_SPEC = importlib.util.spec_from_file_location("rev_0159_mindmate_seminar_rename", _PATH)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError(f"Cannot load {_PATH}")
_REVISION = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_REVISION)


def test_empty_seminar_copy_is_the_one_removed() -> None:
    """Baseline create_all leaves the seminar side empty; collab holds the rows."""
    assert _REVISION.duplicate_drop_side(4, 0, "mindmate_collab_", "mindmate_seminar_") == "dest"


def test_empty_collab_copy_is_removed_when_seminar_has_rows() -> None:
    """A later empty collab twin must not replace a seminar table that has rows."""
    assert _REVISION.duplicate_drop_side(0, 2, "mindmate_collab_", "mindmate_seminar_") == "source"


def test_both_empty_removes_the_target_name() -> None:
    """The migration-built table keeps the name the following revisions alter."""
    assert _REVISION.duplicate_drop_side(0, 0, "mindmate_collab_", "mindmate_seminar_") == "dest"


def test_both_copies_with_rows_are_kept() -> None:
    """Rows on both sides need a person to choose; the migration must not delete them."""
    with pytest.raises(RuntimeError, match="both"):
        _REVISION.duplicate_drop_side(1, 1, "mindmate_collab_", "mindmate_seminar_")
