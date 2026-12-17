"""Thinking-coin coupon batch_id and created_by.

Revision ID: 0189
Revises: 0188
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0189"
down_revision: Union[str, None] = "0188"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "thinking_coin_coupons"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("batch_id", sa.String(length=64), nullable=True))
    op.add_column(
        _TABLE,
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
    )
    op.create_index("ix_thinking_coin_coupons_batch_id", _TABLE, ["batch_id"])
    op.create_index(
        "ix_thinking_coin_coupons_created_by_user_id",
        _TABLE,
        ["created_by_user_id"],
    )
    op.create_foreign_key(
        "fk_thinking_coin_coupons_created_by_user_id",
        _TABLE,
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_thinking_coin_coupons_created_by_user_id", _TABLE, type_="foreignkey")
    op.drop_index("ix_thinking_coin_coupons_created_by_user_id", table_name=_TABLE)
    op.drop_index("ix_thinking_coin_coupons_batch_id", table_name=_TABLE)
    op.drop_column(_TABLE, "created_by_user_id")
    op.drop_column(_TABLE, "batch_id")
