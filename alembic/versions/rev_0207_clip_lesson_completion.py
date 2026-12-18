"""Pin explicit completion and resumable sequence analysis to a saved cut.

Revision ID: 0207
Revises: 0206
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0207"
down_revision: str = "0206"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Grandfather active observations, never infer completion from a source-time ASR job."""
    db = op.get_bind()
    inspector = sa.inspect(db)
    if "finished_revision" not in {col["name"] for col in inspector.get_columns("clip_lessons")}:
        op.add_column("clip_lessons", sa.Column("finished_revision", sa.Integer()))
        db.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
        db.execute(
            sa.text(
                """
                UPDATE clip_lessons l SET finished_revision = l.revision
                 WHERE (l.local_video_key IS NOT NULL OR l.vod_media_id IS NOT NULL)
                   AND EXISTS (
                       SELECT 1 FROM clip_lesson_comments c
                       JOIN clip_lesson_slices s ON s.lesson_id = c.lesson_id AND s.id = c.slice_id
                       WHERE c.lesson_id = l.id AND c.source_version = l.source_version
                         AND NOT c.is_deleted AND c.start_ms IS NOT NULL
                   )
                """
            )
        )
    columns = {col["name"] for col in inspector.get_columns("clip_lesson_analyses")}
    for column in (sa.Column("claim_lesson_id", sa.String(36)), sa.Column("claim_revision", sa.Integer())):
        if column.name not in columns:
            op.add_column("clip_lesson_analyses", column)


def downgrade() -> None:
    """Preserve all observations and prior source-time cache entries."""
    op.drop_column("clip_lesson_analyses", "claim_revision")
    op.drop_column("clip_lesson_analyses", "claim_lesson_id")
    op.drop_column("clip_lessons", "finished_revision")
