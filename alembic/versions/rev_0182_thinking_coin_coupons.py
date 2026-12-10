"""Thinking-coin one-time redeem coupons.

Revision ID: 0182
Revises: 0181
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from utils.db_rls.gap_policies import THINKING_COUPON_EXPR
from utils.db_rls.policy_builder import _create_all_policy, _enable_force

revision: str = "0182"
down_revision: Union[str, None] = "0181"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "thinking_coin_coupons"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(_TABLE):
        op.create_table(
            _TABLE,
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("code", sa.String(length=64), nullable=False),
            sa.Column("coins", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="unused"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("redeemed_by_user_id", sa.Integer(), nullable=True),
            sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("note", sa.String(length=200), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("now()"),
            ),
            sa.ForeignKeyConstraint(
                ["redeemed_by_user_id"],
                ["users.id"],
                ondelete="SET NULL",
            ),
            sa.CheckConstraint("coins > 0", name="ck_thinking_coin_coupons_coins_positive"),
            sa.UniqueConstraint("code", name="uq_thinking_coin_coupons_code"),
        )
        op.create_index("ix_thinking_coin_coupons_code", _TABLE, ["code"])
        op.create_index("ix_thinking_coin_coupons_status", _TABLE, ["status"])
        op.create_index(
            "ix_thinking_coin_coupons_redeemed_by_user_id",
            _TABLE,
            ["redeemed_by_user_id"],
        )

    _enable_force(_TABLE)
    _create_all_policy(_TABLE, f"{_TABLE}_tenant", THINKING_COUPON_EXPR)


def downgrade() -> None:
    """Additive-only migration; downgrading risks dropping live coupon rows."""
