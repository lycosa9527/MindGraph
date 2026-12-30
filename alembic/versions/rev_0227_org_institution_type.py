"""Add organizations.institution_type for partner-school dashboards.

Revision ID: 0227
Revises: 0226
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0227"
down_revision: str = "0226"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "organizations"
_COLUMN = "institution_type"


def upgrade() -> None:
    """Add an optional institution type for organization maps."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if _COLUMN not in columns:
        op.add_column(_TABLE, sa.Column(_COLUMN, sa.String(length=32), nullable=True))


def downgrade() -> None:
    """Additive-only; dropping may discard saved institution types."""
