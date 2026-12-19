"""Add organizations.public_subdomain for school hosts.

Revision ID: 0212
Revises: 0211
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0212"
down_revision: str = "0211"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "organizations"
_COLUMN = "public_subdomain"
_INDEX = "ix_organizations_public_subdomain"


def upgrade() -> None:
    """Add a unique school hostname slug."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns(_TABLE)}
    if _COLUMN not in columns:
        op.add_column(_TABLE, sa.Column(_COLUMN, sa.String(length=63), nullable=True))
        inspector = sa.inspect(bind)
    indexes = {index["name"] for index in inspector.get_indexes(_TABLE)}
    uniques = {constraint["name"] for constraint in inspector.get_unique_constraints(_TABLE)}
    if _INDEX not in indexes and _INDEX not in uniques:
        op.create_index(_INDEX, _TABLE, [_COLUMN], unique=True)


def downgrade() -> None:
    """Additive-only; dropping may discard saved school hosts."""
