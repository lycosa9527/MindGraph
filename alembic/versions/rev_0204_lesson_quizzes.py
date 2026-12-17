"""Keep a learner's shuffled quiz and result on their existing lesson watch.

Revision ID: 0204
Revises: 0203
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0204"
down_revision: str = "0203"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_WATCHES = "training_center_watches"


def upgrade() -> None:
    """Existing coverage unlocks quizzes but does not count as answering them."""
    op.add_column(_WATCHES, sa.Column("quiz_attempt", sa.JSON(none_as_null=True), nullable=True))
    op.add_column(_WATCHES, sa.Column("quiz_score", sa.Integer(), nullable=True))
    op.add_column(_WATCHES, sa.Column("quiz_completed_at", sa.DateTime(timezone=True), nullable=True))
    # Revision 0195 seeds 90 even on a fresh database. Preserve legacy VOD
    # installations and any explicitly customized percentage.
    db = op.get_bind()
    if db.dialect.name == "postgresql":
        db.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    db.execute(
        sa.text(
            "UPDATE training_center_settings SET watch_percent = 95 "
            "WHERE id = 'default' AND watch_percent = 90 AND NOT EXISTS "
            "(SELECT 1 FROM training_center_lessons WHERE object_key IS NULL OR object_key = '')"
        )
    )


def downgrade() -> None:
    """Remove quiz state without changing the playback ledger."""
    op.drop_column(_WATCHES, "quiz_completed_at")
    op.drop_column(_WATCHES, "quiz_score")
    op.drop_column(_WATCHES, "quiz_attempt")
