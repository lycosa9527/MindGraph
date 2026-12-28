"""Add organizations.sso_locked for school SSO usage lock.

Revision ID: 0224
Revises: 0223
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0224"
down_revision: str = "0223"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "organizations"
_COLUMN = "sso_locked"


def upgrade() -> None:
    """Add the school SSO usage lock, defaulting to unlocked."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if _COLUMN not in columns:
        op.add_column(
            _TABLE,
            sa.Column(_COLUMN, sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    """Additive-only; dropping may discard saved school SSO locks."""
