"""Training-center courses can store a shared cover image key.

Revision ID: 0198
Revises: 0197

The key points at ``shared/training-center/covers/<course-id>.<ext>``.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0198"
down_revision: Union[str, None] = "0197"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the optional cover object key."""
    op.add_column(
        "training_center_courses",
        sa.Column("cover_key", sa.String(length=240), nullable=True),
    )


def downgrade() -> None:
    """Drop the cover object key."""
    op.drop_column("training_center_courses", "cover_key")
