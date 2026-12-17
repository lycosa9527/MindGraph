"""Enforce payment identities and schedule reconciliation of open checkouts.

Revision ID: 0194
Revises: 0193
"""

import sqlalchemy as sa
from alembic import op

revision = "0194"
down_revision = "0193"
branch_labels = None
depends_on = None

_IDENTITIES = (
    ("market_payments", "trade_no"),
    ("market_payments", "notify_id"),
    ("market_subscriptions", "alipay_agreement_id"),
)


def _identity_indexes(*, unique: bool) -> None:
    """Never silently merge conflicting financial records; abort the migration."""
    for table, column in _IDENTITIES:
        name = f"ix_{table}_{column}"
        indexes = sa.inspect(op.get_bind()).get_indexes(table)
        current = next((idx for idx in indexes if idx["name"] == name), None)
        if current is not None:
            if bool(current["unique"]) == unique:
                continue
            op.drop_index(name, table_name=table)
        op.create_index(name, table, [column], unique=unique)


def upgrade() -> None:
    """Support existing deployments and fresh installs created from ORM metadata."""
    _identity_indexes(unique=True)
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_market_subscriptions_open "
        "ON market_subscriptions (user_id, listing_id) WHERE status IN ('pending', 'active', 'past_due')"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_thinking_coin_alipay_order "
        "ON thinking_coin_ledger (ref_id) WHERE reason = 'alipay_purchase' AND ref_type = 'market_order'"
    )
    op.execute("ALTER TABLE market_orders ADD COLUMN IF NOT EXISTS next_query_at timestamp")
    op.execute("ALTER TABLE market_orders ADD COLUMN IF NOT EXISTS gateway_closed_at timestamp")
    op.execute("ALTER TABLE market_orders ADD COLUMN IF NOT EXISTS review_reason varchar(64)")
    op.execute("ALTER TABLE market_orders ADD COLUMN IF NOT EXISTS access_days integer")
    op.execute("ALTER TABLE market_subscriptions ADD COLUMN IF NOT EXISTS agreed_price_minor integer")
    op.execute("ALTER TABLE market_subscriptions ADD COLUMN IF NOT EXISTS agreed_interval varchar(8)")
    op.execute("SELECT set_config('app.rls_mode', 'system', true)")
    op.execute(
        "UPDATE market_orders SET next_query_at = now() AT TIME ZONE 'UTC' "
        "WHERE status IN ('pending', 'closed') AND subscription_id IS NULL "
        "AND created_at >= (now() AT TIME ZONE 'UTC') - interval '24 hours'"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_market_orders_due ON market_orders (next_query_at) "
        "WHERE next_query_at IS NOT NULL"
    )
    # Prior trade queries could grant an entitlement when the buyer couldn't load
    # the listing. Surface discrepancies; never infer a balance adjustment here.
    op.execute(
        """
        UPDATE market_orders o SET review_reason = 'coin_credit_mismatch'
        FROM market_listings l
        WHERE o.listing_id = l.id AND l.listing_kind = 'thinking_coin_topup'
          AND o.status = 'paid' AND o.review_reason IS NULL
          AND NOT EXISTS (
              SELECT 1 FROM thinking_coin_ledger c
              WHERE c.reason = 'alipay_purchase' AND c.ref_type = 'market_order'
                AND c.ref_id = o.id::text AND c.user_id = o.user_id
                AND c.delta > 0 AND (o.granted_coins IS NULL OR c.delta = o.granted_coins)
          )
        """
    )
    op.execute(
        "UPDATE market_orders SET status = 'closed', review_reason = 'unresolved_trade' "
        "WHERE status = 'pending' AND subscription_id IS NULL AND next_query_at IS NULL "
        "AND created_at < (now() AT TIME ZONE 'UTC') - interval '24 hours'"
    )


def downgrade() -> None:
    """Remove scheduling metadata; keep all payment and ledger rows."""
    op.drop_index("ix_market_orders_due", table_name="market_orders")
    op.drop_column("market_subscriptions", "agreed_interval")
    op.drop_column("market_subscriptions", "agreed_price_minor")
    op.drop_column("market_orders", "access_days")
    op.drop_column("market_orders", "review_reason")
    op.drop_column("market_orders", "gateway_closed_at")
    op.drop_column("market_orders", "next_query_at")
    op.drop_index("uq_thinking_coin_alipay_order", table_name="thinking_coin_ledger")
    op.drop_index("uq_market_subscriptions_open", table_name="market_subscriptions")
    _identity_indexes(unique=False)
