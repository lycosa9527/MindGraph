"""Shared diagram rows on the library list stay column-projected."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from services.diagram_shares.access import annotate_library_shares


@pytest.mark.asyncio
async def test_annotate_library_shares_projects_card_columns() -> None:
    """Recipient rows load list columns and JSON flags, not the full diagram spec."""
    granted = MagicMock()
    granted.all.return_value = [("owned-1",)]
    received_row = SimpleNamespace(
        id="shared-1",
        title="Shared",
        diagram_type="mindmap",
        thumbnail=None,
        updated_at=datetime(2026, 1, 2, tzinfo=UTC),
        source_channel=None,
        workshop_code=None,
        workshop_expires_at=None,
        learning_sheet_flag=True,
        learning_sheet_camel=False,
        is_pinned=True,
        folder_id="folder-1",
    )
    received = MagicMock()
    received.all.return_value = [received_row]
    db = AsyncMock()
    db.execute = AsyncMock(side_effect=[granted, received])
    items: list[dict[str, object]] = [{"id": "owned-1", "title": "Mine"}]

    await annotate_library_shares(db, 9, items)

    stmt = db.execute.await_args_list[1].args[0]
    compiled = str(stmt.compile(dialect=postgresql.dialect()))
    selected = [column.key for column in stmt.selected_columns]
    assert "spec" not in selected
    assert "learning_sheet_flag" in selected
    assert "learning_sheet_camel" in selected
    assert "diagrams.spec" in compiled
    assert items[0]["shared"] is True
    assert items[1]["id"] == "shared-1"
    assert items[1]["share_role"] == "recipient"
    assert items[1]["is_learning_sheet"] is True
    assert items[1]["is_pinned"] is True
    assert items[1]["folder_id"] == "folder-1"
