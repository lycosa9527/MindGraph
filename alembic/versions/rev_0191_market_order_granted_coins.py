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
    op.add_column(_TABLE, sa.Column(_COLUMN, sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column(_TABLE, _COLUMN)
