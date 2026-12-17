"""Freeze the slides learners see; autosave edits only the draft.

Courses already marked ready are published as they stand, so running classes
and the required tutorial keep playing after the upgrade.

Revision ID: 0182
Revises: 0181
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0182"
down_revision: Union[str, None] = "0181"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_BACKFILL = """
UPDATE training_courses AS c
SET published = jsonb_build_object(
        'steps', COALESCE(
            (
                SELECT jsonb_agg(
                    jsonb_build_object(
                        'id', s.id,
                        'position', s.position,
                        'step_type', s.step_type,
                        'payload', s.payload
                    )
                    ORDER BY s.position
                )
                FROM training_course_steps AS s
                WHERE s.course_id = c.id
            ),
            '[]'::jsonb
        )
    ),
    published_at = COALESCE(c.updated_at, now())
WHERE c.status = 'ready' AND c.published IS NULL
  AND EXISTS (SELECT 1 FROM training_course_steps AS s WHERE s.course_id = c.id)
"""


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("training_courses"):
        return
    op.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    columns = {column["name"] for column in sa.inspect(bind).get_columns("training_courses")}
    if "published" not in columns:
        op.add_column(
            "training_courses",
            sa.Column("published", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        )
    if "published_at" not in columns:
        op.add_column("training_courses", sa.Column("published_at", sa.DateTime(), nullable=True))
    if sa.inspect(bind).has_table("training_course_steps"):
        op.execute(_BACKFILL)


def downgrade() -> None:
    """Additive-only migration; downgrading risks dropping columns on legacy DBs."""
