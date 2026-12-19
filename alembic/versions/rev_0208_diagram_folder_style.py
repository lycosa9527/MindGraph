"""Store the artwork color chosen for each diagram archive folder.

Revision ID: 0208
Revises: 0207
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0208"
down_revision: str = "0207"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "diagram_folders"
_COLUMN = "style"


def upgrade() -> None:
    """Existing folders keep the default blue artwork."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if _COLUMN in columns:
        return
    op.add_column(
        _TABLE,
        sa.Column(_COLUMN, sa.String(length=16), nullable=False, server_default="blue"),
    )


def downgrade() -> None:
    """Drop the folder artwork color."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        return
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if _COLUMN not in columns:
        return
    op.drop_column(_TABLE, _COLUMN)
