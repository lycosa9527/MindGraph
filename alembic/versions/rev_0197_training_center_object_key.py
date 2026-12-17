"""Shared training-center lessons point at a COS object, not a local VOD row.

Revision ID: 0197
Revises: 0196

The object key is the same on every server (``shared/training-center/...``).
Watch clocks stay in this database.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0197"
down_revision: Union[str, None] = "0196"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the shared object key beside the optional VOD catalog id."""
    op.add_column(
        "training_center_lessons",
        sa.Column("object_key", sa.String(length=240), nullable=True),
    )


def downgrade() -> None:
    """Drop the shared object key."""
    op.drop_column("training_center_lessons", "object_key")
