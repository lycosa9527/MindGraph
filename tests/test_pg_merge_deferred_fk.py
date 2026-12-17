"""document_batches.diagram_id is stored after diagrams merge, not during insert."""

from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from services.admin.pg_merge_deferred_fk import (
    deferred_fk_rows,
    flush_deferred_for_table,
    peel_deferred_fks,
)

_DIAGRAM = "cfa5ee30-bbd0-46e5-bc33-965e2f933242"
_MISSING = "1c579c89-6cf3-44e4-81e1-ab6709aeff6c"
_REMAPS = {"diagram_id": "diagrams"}


def test_peel_keeps_diagram_already_on_live() -> None:
    """A diagram that is already in the live table can be inserted as-is."""
    values = {"diagram_id": _DIAGRAM, "user_id": 2121}
    held = peel_deferred_fks(values, _REMAPS, {}, {"diagrams": {_DIAGRAM}})
    assert not held
    assert values["diagram_id"] == _DIAGRAM


def test_peel_defers_serial_id_even_when_that_integer_exists_live() -> None:
    """A live user id 3 is not the staging user 3. The link is filled after remap."""
    values = {"invited_by_user_id": 3}
    held = peel_deferred_fks(values, {"invited_by_user_id": "users"}, {}, {"users": {3}})
    assert values["invited_by_user_id"] is None
    assert held["invited_by_user_id"] == ("users", 3)


def test_peel_nulls_diagram_that_has_not_merged_yet() -> None:
    """Batches insert before diagrams, so a not-yet-present diagram id is cleared."""
    values = {"diagram_id": _DIAGRAM, "name": "新思维导图"}
    held = peel_deferred_fks(values, _REMAPS, {}, {"diagrams": set()})
    assert values["diagram_id"] is None
    assert held["diagram_id"] == ("diagrams", _DIAGRAM)
    assert deferred_fk_rows("document_batches", "id", 85, held) == [
        {
            "table": "document_batches",
            "pk_col": "id",
            "pk": 85,
            "column": "diagram_id",
            "source_table": "diagrams",
            "old_value": _DIAGRAM,
        }
    ]


def test_deferred_rows_empty_when_insert_did_not_land() -> None:
    """A rolled-back batch insert must not schedule a later diagram_id update."""
    held = {"diagram_id": ("diagrams", _DIAGRAM)}
    assert deferred_fk_rows("document_batches", "id", None, held) == []


def _batch_engine() -> Engine:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE document_batches (id INTEGER PRIMARY KEY, diagram_id VARCHAR(36))"))
        conn.execute(text("INSERT INTO document_batches (id, diagram_id) VALUES (85, NULL), (86, NULL)"))
    return engine


def test_flush_fills_merged_diagram_and_leaves_missing_null() -> None:
    """After diagrams merge, restored ids point at real rows; orphans stay NULL."""
    engine = _batch_engine()
    pending = deferred_fk_rows(
        "document_batches",
        "id",
        85,
        {"diagram_id": ("diagrams", _DIAGRAM)},
    ) + deferred_fk_rows(
        "document_batches",
        "id",
        86,
        {"diagram_id": ("diagrams", _MISSING)},
    )
    flush_deferred_for_table(engine, pending, {"diagrams": {_DIAGRAM: _DIAGRAM}}, "diagrams")
    assert not pending
    with engine.connect() as conn:
        kept = conn.execute(text("SELECT diagram_id FROM document_batches WHERE id = 85")).scalar()
        dropped = conn.execute(text("SELECT diagram_id FROM document_batches WHERE id = 86")).scalar()
    assert kept == _DIAGRAM
    assert dropped is None
