"""Add organizations.city for privatized-school location.

Revision ID: 0223
Revises: 0222
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0223"
down_revision: str = "0222"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "organizations"
_COLUMN = "city"


def upgrade() -> None:
    """Add an optional city label for organization maps."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if _COLUMN not in columns:
        op.add_column(_TABLE, sa.Column(_COLUMN, sa.String(length=64), nullable=True))


def downgrade() -> None:
    """Additive-only; dropping may discard saved organization cities."""
