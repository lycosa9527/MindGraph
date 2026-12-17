"""Record credited training activity without inferring history from lease heartbeats.

Revision ID: 0199
Revises: 0198
"""

from typing import Sequence

import sqlalchemy as sa
from alembic import op

from utils.db_rls.split_policies import create_split_policies

revision: str = "0199"
down_revision: str = "0198"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_WATCHES = "training_center_watches"
_ACTIVITIES = "training_center_activities"
_ACCESS = "rls_is_system_mode()"


def upgrade() -> None:
    """Leave both markers null on legacy watches until a beat earns credit."""
    op.add_column(_WATCHES, sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(_WATCHES, sa.Column("last_activity_session_id", sa.String(36), nullable=True))
    op.create_table(
        _ACTIVITIES,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "lesson_id", sa.String(36), sa.ForeignKey("training_center_lessons.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("position_ms", sa.Integer(), nullable=False),
        sa.Column("credited_ms", sa.Integer(), nullable=False),
        sa.CheckConstraint("kind IN ('started', 'resumed', 'completed')", name="ck_training_center_activities_kind"),
    )
    op.create_index("ix_training_center_activities_recent", _ACTIVITIES, ["user_id", "occurred_at", "id"])
    op.create_index("ix_training_center_activities_lesson_id", _ACTIVITIES, ["lesson_id"])
    op.execute(sa.text(f'ALTER TABLE "{_ACTIVITIES}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{_ACTIVITIES}" FORCE ROW LEVEL SECURITY'))
    # A fresh 0001 creates current ORM tables before the catalog policy replay.
    for suffix in ("select", "write", "update", "delete"):
        op.execute(sa.text(f'DROP POLICY IF EXISTS "{_ACTIVITIES}_{suffix}" ON "{_ACTIVITIES}"'))
    create_split_policies(_ACTIVITIES, _ACCESS, _ACCESS)


def downgrade() -> None:
    """Remove activity tracking while keeping the original watch clocks."""
    op.drop_table(_ACTIVITIES)
    op.drop_column(_WATCHES, "last_activity_session_id")
    op.drop_column(_WATCHES, "last_activity_at")
