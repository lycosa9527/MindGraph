"""token_usage.stream_entry_id for idempotent Redis stream flushes.

Revision ID: 0190
Revises: 0189
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0190"
down_revision: Union[str, None] = "0189"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "token_usage"
_COLUMN = "stream_entry_id"
_INDEX = "uq_token_usage_stream_entry_id"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column(_COLUMN, sa.String(length=64), nullable=True))
    with op.get_context().autocommit_block():
        op.execute(f"CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS {_INDEX} ON {_TABLE} ({_COLUMN})")


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(f'DROP INDEX CONCURRENTLY IF EXISTS "{_INDEX}"')
    op.drop_column(_TABLE, _COLUMN)
