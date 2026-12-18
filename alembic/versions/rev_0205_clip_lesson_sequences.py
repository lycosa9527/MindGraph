"""Versioned clip sequences and source-anchored observations.

Revision ID: 0205
Revises: 0204
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from utils.db_rls.clip_lesson_policies import install_clip_lesson_policies

revision: str = "0205"
down_revision: str = "0204"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LESSONS = "clip_lessons"
_SLICES = "clip_lesson_slices"
_COMMENTS = "clip_lesson_comments"

# Always include the beginning of the trim, even if the first chapter starts later.
_BACKFILL = """
WITH boundaries AS (
    SELECT l.id AS lesson_id, l.trim_start_ms AS start_ms, l.trim_end_ms,
           coalesce(c.title, l.title) AS title
      FROM clip_lessons l
      LEFT JOIN clip_lesson_chapters c ON c.lesson_id = l.id AND c.start_ms = l.trim_start_ms
     WHERE l.source_version = 1
    UNION ALL
    SELECT l.id, c.start_ms, l.trim_end_ms, c.title
      FROM clip_lessons l JOIN clip_lesson_chapters c ON c.lesson_id = l.id
     WHERE l.source_version = 1 AND c.start_ms > l.trim_start_ms
       AND (l.trim_end_ms IS NULL OR c.start_ms < l.trim_end_ms)
)
INSERT INTO clip_lesson_slices (id, lesson_id, position, title, start_ms, end_ms)
SELECT gen_random_uuid()::text, lesson_id, row_number() OVER timeline - 1, title,
       start_ms, lead(start_ms, 1, trim_end_ms) OVER timeline
  FROM boundaries
 WINDOW timeline AS (PARTITION BY lesson_id ORDER BY start_ms)
"""


def upgrade() -> None:
    """Preserve each old recording's playback window, authors, deck and discussions."""
    db = op.get_bind()
    inspector = sa.inspect(db)
    db.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    lesson_columns = {col["name"] for col in inspector.get_columns(_LESSONS)}
    if "revision" not in lesson_columns:
        op.add_column(_LESSONS, sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
    if "source_version" not in lesson_columns:
        op.add_column(_LESSONS, sa.Column("source_version", sa.Integer(), nullable=False, server_default="0"))
    if not inspector.has_table(_SLICES):
        op.create_table(
            _SLICES,
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("lesson_id", sa.String(36), sa.ForeignKey("clip_lessons.id", ondelete="CASCADE"), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("start_ms", sa.Integer(), nullable=False),
            sa.Column("end_ms", sa.Integer(), nullable=True),
            sa.UniqueConstraint("lesson_id", "position", name="uq_clip_lesson_slices_position"),
            sa.CheckConstraint("start_ms >= 0 AND (end_ms IS NULL OR end_ms > start_ms)", name="ck_clip_slice_range"),
        )
    if "source_version" not in lesson_columns:
        db.execute(
            sa.text(
                "UPDATE clip_lessons SET source_version = 1 WHERE vod_media_id IS NOT NULL OR local_video_key IS NOT NULL"
            )
        )
        db.execute(sa.text(_BACKFILL))
    comment_columns = {col["name"] for col in inspector.get_columns(_COMMENTS)}
    for column in (
        sa.Column("slice_id", sa.String(36), nullable=True),
        sa.Column("source_version", sa.Integer(), nullable=True),
        sa.Column("start_ms", sa.Integer(), nullable=True),
        sa.Column("end_ms", sa.Integer(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("marks", sa.JSON(), nullable=False, server_default="[]"),
    ):
        if column.name not in comment_columns:
            op.add_column(_COMMENTS, column)
    install_clip_lesson_policies()


def downgrade() -> None:
    """Return to the retained trim, chapters and plain comment bodies."""
    for column in ("marks", "tags", "end_ms", "start_ms", "source_version", "slice_id"):
        op.drop_column(_COMMENTS, column)
    op.drop_table(_SLICES)
    op.drop_column(_LESSONS, "source_version")
    op.drop_column(_LESSONS, "revision")
