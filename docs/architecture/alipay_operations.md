# Alipay rollout and reconciliation

**English** · [中文](../zh/architecture/alipay_operations.md)

MindGraph sells CNY products via Alipay PC website checkout. The catalog and
agreements require `FEATURE_MARKETS`; one-time thinking-coin packs require
`FEATURE_THINKING_COINS`. Either flag keeps the shared callback and trade
reconciliation worker running. Leave one enabled until all open payments have
settled. Do not use a sandbox app against the production database.

## Before rollout

1. Back up PostgreSQL. On a restored copy, check these counts under a role
   that can read all payment rows. Every query should return **no rows**.
   Resolve conflicts against Alipay statements and retain the audit trail;
   revision `0194` deliberately fails on duplicates rather than deleting them.

   ```sql
   SELECT trade_no, count(*) FROM market_payments
     WHERE trade_no IS NOT NULL GROUP BY trade_no HAVING count(*) > 1;
   SELECT notify_id, count(*) FROM market_payments
     WHERE notify_id IS NOT NULL GROUP BY notify_id HAVING count(*) > 1;
   SELECT alipay_agreement_id, count(*) FROM market_subscriptions
     WHERE alipay_agreement_id IS NOT NULL GROUP BY alipay_agreement_id HAVING count(*) > 1;
   SELECT user_id, listing_id, count(*) FROM market_subscriptions
     WHERE status IN ('pending', 'active', 'past_due')
     GROUP BY user_id, listing_id HAVING count(*) > 1;
   SELECT ref_id, count(*) FROM thinking_coin_ledger
     WHERE reason = 'alipay_purchase' AND ref_type = 'market_order' AND ref_id IS NOT NULL
     GROUP BY ref_id HAVING count(*) > 1;
   ```

   Separately review legacy access granted on signing without a recorded
   payment. Reconcile against merchant statements before changing access.
   Migration `0194` does not revoke these grants.

   ```sql
   SELECT s.id, s.user_id, s.listing_id, e.expires_at
   FROM market_subscriptions s JOIN market_entitlements e ON e.subscription_id = s.id
   WHERE NOT EXISTS (
     SELECT 1 FROM market_orders o WHERE o.subscription_id = s.id AND o.status = 'paid'
   );
   ```

2. Schedule a maintenance window for index creation and backfill. Stop old
   writers, apply Alembic through `0194`, then deploy backend and frontend
   together. Rolling back the migration removes review and scheduling metadata;
   export outstanding review records first.
3. Set `ALIPAY_APP_ID`, `ALIPAY_SANDBOX=false`, `ALIPAY_NOTIFY_BASE_URL` and
   `EXTERNAL_BASE_URL` to the live app and public HTTPS origins. Use the
   credential mode in `env.example`. For public-key mode supply the seller PID
   via `ALIPAY_SELLER_ID`; in certificate mode provide it if the app certificate
   does not identify it. Confirm merchant authorization for 电脑网站支付.
4. Confirm the published catalog, prices, and coin amounts. Seeded `demo-`
   listings are excluded. Invalid stored catalogs suspend purchases until the
   administrator republishes. Existing agreements predating term snapshots
   rely on their original listings: retain those prices and intervals.

## Acceptance in a separate sandbox

- Register `POST /api/markets/payments/alipay/notify` under the public notify
  origin. Confirm a paid order returns plain `success`, one payment row and
  exactly one wallet credit or access grant. Repeat delivery and check again.
- Browser return after thinking-coin checkout is `/thinking-coins/upgrade`.
  Catalog checkout returns to `/mindgraph`. Agreement sign returns to
  `/thinking-coins/upgrade`.
- Submit the same pack twice within 15 minutes: the merchant number must
  match. Reopening the cashier must not extend the deadline.
- Complete a payment without returning to the site. Confirm recovery via
  trade query with the callback delayed. An expired unpaid checkout cannot
  be reopened; a late confirmed charge after local expiry still settles once.
  If Alipay has already reported `TRADE_CLOSED`, a conflicting success must
  go to manual review without issuing coins or access.
- Agreement signing alone is not a charge. Before publishing subscriptions,
  confirm the merchant's recurring collection arrangement actually generates
  paid trade notices with `agreement_no`, `out_trade_no`, and `trade_no`.
  This service handles signing, cancellation and settlement, not initiation
  of scheduled deductions. Set `ALIPAY_RECURRING_COLLECTION_ENABLED=true`
  in the sandbox to test cancellation and renewal. Leave it off in production
  until the external collector is verified. With `FEATURE_MARKETS` on,
  existing agreements can still be viewed and cancelled while signups are off.

## Operations

Compare the Alipay daily statement with `market_orders` and `market_payments`
by merchant number, gateway trade number, amount and currency. `paid_at` is
the UTC time MindGraph recorded payment, not the provider's statement date.
Review exceptions in the thinking-coin order panel or query:

```sql
SELECT id, out_trade_no, alipay_trade_no, status, amount_minor, gateway_closed_at, review_reason, next_query_at
FROM market_orders
WHERE review_reason IS NOT NULL OR next_query_at < (now() AT TIME ZONE 'UTC') - interval '5 minutes'
ORDER BY id;
```

Alert on overdue work, `[Markets]` settlement errors and any new review
reason. Workers claim due orders every 30 seconds. The first lookup is due
after two minutes; unresolved orders retry after three minutes. After 24
hours `unresolved_trade` needs statement reconciliation, even if Alipay
configuration was unavailable. A local `closed` status alone does not prove
that Alipay took no money. `gateway_closed_at` records when MindGraph observed
an unpaid gateway closure. For `payment_after_closure`, match the conflicting
events to the statement and check for refunds before granting anything.

`coin_credit_mismatch` flags historical paid orders with a missing or
inconsistent credit. `refund` and `payment_after_cancellation` require
merchant review. Check partial refunds, credits already spent and access
already used before approving any adjustment. Keep the original purchase
ledger entry; do not replay checkout or manually flip a status to issue a
credit. Review flags do not issue refunds or claw back coins.
