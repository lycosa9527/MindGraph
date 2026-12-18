"""Persist recording analysis jobs without granting lesson edit access.

Revision ID: 0206
Revises: 0205
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from utils.db_rls.split_policies import create_split_policies

revision: str = "0206"
down_revision: str = "0205"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "clip_lesson_analyses"


def upgrade() -> None:
    """A private recording follows its lesson; shared recordings outlive individual mirrors."""
    if not sa.inspect(op.get_bind()).has_table(_TABLE):
        op.create_table(
            _TABLE,
            sa.Column("recording", sa.String(256), primary_key=True),
            sa.Column("lesson_id", sa.String(36), sa.ForeignKey("clip_lessons.id", ondelete="CASCADE")),
            sa.Column("source_version", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("job_id", sa.String(36), nullable=False),
            sa.Column("lease_until", sa.DateTime(timezone=True), nullable=False),
            sa.Column("task_id", sa.String(128)),
            sa.Column("cues", sa.JSON(), nullable=False),
            sa.Column("activities", sa.JSON(), nullable=False),
        )
    op.execute(sa.text(f"ALTER TABLE {_TABLE} ENABLE ROW LEVEL SECURITY"))
    op.execute(sa.text(f"ALTER TABLE {_TABLE} FORCE ROW LEVEL SECURITY"))
    for suffix in ("select", "write", "update", "delete"):
        op.execute(sa.text(f"DROP POLICY IF EXISTS {_TABLE}_{suffix} ON {_TABLE}"))
    create_split_policies(_TABLE, "rls_is_system_mode()", "rls_is_system_mode()")


def downgrade() -> None:
    """Keep lessons, recording files and human-authored chapters intact."""
    op.drop_table(_TABLE)
