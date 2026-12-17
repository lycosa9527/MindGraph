"""Snapshot the old completion rule before switching ZGQ to unique coverage.

Revision ID: 0201
Revises: 0200
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0201"
down_revision: str = "0200"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COURSE = "7f3a1c2e-4b58-4d1a-9e60-a1c0de000001"
_LESSONS = {
    f"7f3a1c2e-4b58-4d1a-9e60-a1c0de{lecture:04d}{part:02d}"
    for lecture, count in enumerate((5, 3, 2, 2, 5, 3, 2, 2, 3, 3), start=1)
    for part in range(1, count + 1)
}
_WATCHES = "training_center_watches"


def upgrade() -> None:
    """Freeze completed lessons and conservatively reconstruct unfinished prefixes."""
    op.add_column(_WATCHES, sa.Column("watched_ranges", sa.JSON(), nullable=True))
    db = op.get_bind()
    if db.dialect.name == "postgresql":
        db.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    outline = db.scalar(
        sa.text("SELECT outline_overrides FROM training_center_courses WHERE id = :course")
        .columns(outline_overrides=sa.JSON())
        .bindparams(course=_COURSE)
    )
    overrides = {entry["id"]: entry["duration_ms"] for entry in outline or [] if "duration_ms" in entry}
    percent = db.scalar(sa.text("SELECT watch_percent FROM training_center_settings WHERE id = 'default'"))
    percent = min(100, max(1, percent if percent is not None else 90))
    lessons = db.execute(
        sa.text("SELECT id, duration_ms FROM training_center_lessons WHERE course_id = :course"),
        {"course": _COURSE},
    ).all()
    # Use a set-based update per lesson; never load the learner population into memory.
    array = sa.func.json_build_array if db.dialect.name == "postgresql" else sa.func.json_array
    watches = sa.table(
        _WATCHES,
        sa.column("lesson_id", sa.String()),
        sa.column("credited_ms", sa.Integer()),
        sa.column("max_position_ms", sa.Integer()),
        sa.column("last_position_ms", sa.Integer()),
        sa.column("watched_ranges", sa.JSON()),
    )
    cols = watches.c
    for lesson_id, catalog_duration in lessons:
        if lesson_id not in _LESSONS:
            continue
        duration = overrides.get(lesson_id, catalog_duration)
        need = max(1, duration * percent // 100)
        prefix = sa.case(
            (cols.credited_ms >= need, duration),
            (cols.credited_ms < cols.max_position_ms, cols.credited_ms),
            else_=cols.max_position_ms,
        )
        db.execute(
            watches.update()
            .where(cols.lesson_id == lesson_id)
            .values(
                watched_ranges=sa.case((prefix > 0, array(array(0, prefix))), else_=array()),
                credited_ms=prefix,
                max_position_ms=sa.case((cols.max_position_ms < prefix, prefix), else_=cols.max_position_ms),
                last_position_ms=sa.case((cols.last_position_ms > prefix, prefix), else_=cols.last_position_ms),
            )
        )


def downgrade() -> None:
    """Drop interval data; the sequential player may only replay the contiguous prefix."""
    db = op.get_bind()
    if db.dialect.name == "postgresql":
        db.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    watches = sa.table(
        _WATCHES,
        sa.column("watched_ranges", sa.JSON()),
        sa.column("max_position_ms", sa.Integer()),
        sa.column("last_position_ms", sa.Integer()),
    )
    cols = watches.c
    prefix = sa.func.coalesce(cols.watched_ranges[0][1].as_integer(), 0)
    frontier = sa.case((cols.watched_ranges[0][0].as_integer() == 0, prefix), else_=0)
    db.execute(
        watches.update()
        .where(cols.watched_ranges.is_not(None))
        .values(
            max_position_ms=frontier,
            last_position_ms=sa.case((cols.last_position_ms > frontier, frontier), else_=cols.last_position_ms),
        )
    )
    op.drop_column(_WATCHES, "watched_ranges")
