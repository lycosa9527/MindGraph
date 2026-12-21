"""Manifest count comparison used by CLI and admin restore."""

from __future__ import annotations

from services.utils.pg_backup_manifest import compare_manifest_row_counts


def test_compare_manifest_row_counts_reports_missing_mismatch_and_extra() -> None:
    """Restore verification uses the same missing / mismatch / extra split."""
    missing, mismatches, extra = compare_manifest_row_counts(
        {"users": 2, "diagrams": 4, "gone": 1},
        {"users": 2, "diagrams": 3, "new_table": 9},
    )
    assert missing == ["gone"]
    assert mismatches == [("diagrams", 4, 3)]
    assert extra == ["new_table"]
