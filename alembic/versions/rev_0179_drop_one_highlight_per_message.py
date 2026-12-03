"""Drop the one-pin-per-message unique index if 0178 left it in place.

Revision ID: 0179
Revises: 0178
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0179"
down_revision: Union[str, None] = "0178"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_UNIQUE = "uq_mm_seminar_highlight_message_creator"


def upgrade() -> None:
    """Partial unique indexes are easy to miss in inspector.get_indexes()."""
    op.execute(sa.text(f'DROP INDEX IF EXISTS "{_OLD_UNIQUE}"'))


def downgrade() -> None:
    """0178 recreates this index when rolling back past excerpts."""
    pass
