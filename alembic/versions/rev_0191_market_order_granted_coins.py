"""market_orders.granted_coins snapshots a thinking-coin pack at checkout.

Revision ID: 0191
Revises: 0190
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0191"
down_revision: Union[str, None] = "0190"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "market_orders"
_COLUMN = "granted_coins"


def upgrade() -> None:
    """Add the checkout coin snapshot if the baseline did not create it."""
    if not any(col["name"] == _COLUMN for col in sa.inspect(op.get_bind()).get_columns(_TABLE)):
        op.add_column(_TABLE, sa.Column(_COLUMN, sa.Integer(), nullable=True))


def downgrade() -> None:
    """Remove the checkout coin snapshot from market orders."""
    op.drop_column(_TABLE, _COLUMN)
