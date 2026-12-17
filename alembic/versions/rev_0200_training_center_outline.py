"""Keep optional course outline overrides local to this deployment.

Revision ID: 0200
Revises: 0199
"""

from typing import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0200"
down_revision: str = "0199"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Existing courses continue to use their original catalog and planned sections."""
    op.add_column("training_center_courses", sa.Column("outline_overrides", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Discard only local outline edits."""
    op.drop_column("training_center_courses", "outline_overrides")
