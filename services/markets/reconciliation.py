"""Recover missing Alipay callbacks even if the buyer never returns to the site."""

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import config
from models.domain.markets import MarketOrder
from services.admin.db_restore_gate import DatabaseRestoreInProgress, is_db_restore_in_progress
from services.markets.alipay_common import utc_now_naive
from services.markets.alipay_settings import load_alipay_config
from services.markets.alipay_trade_query import query_trade_by_out_trade_no
from services.markets.notify_process import fulfill_pending_order_from_query
from services.utils.error_types import DATABASE_ERRORS
from services.utils.infra_outage_log import log_database_loop_failure, log_transient_recovery
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)
_BATCH_SIZE = 8
_RETRY_DELAY = timedelta(minutes=3)
_REVIEW_AFTER = timedelta(hours=24)
_OUTAGE_KEY = "markets.reconciliation"


async def _claim_due_orders(
    session: AsyncSession, now: datetime, lease_until: datetime
) -> list[tuple[int, str, datetime]]:
    """Lease work across workers, committing before Alipay I/O. Crashed leases expire."""
    due = (
        select(MarketOrder.id)
        .where(MarketOrder.next_query_at <= now, MarketOrder.status.in_(("pending", "closed")))
        .order_by(MarketOrder.next_query_at, MarketOrder.id)
        .limit(_BATCH_SIZE)
        .with_for_update(skip_locked=True)
    )
    rows = await session.execute(
        update(MarketOrder)
        .where(MarketOrder.id.in_(due))
        .values(next_query_at=lease_until)
        .returning(MarketOrder.id, MarketOrder.out_trade_no, MarketOrder.created_at)
        .execution_options(synchronize_session=False)
    )
    batch = [(row.id, row.out_trade_no, row.created_at) for row in rows]
    await session.commit()
    return batch


async def _flag_unresolved(order_ids: list[int], lease_until: datetime) -> None:
    """Bound retries on persistent failures without treating an outage as a failed charge."""
    async with system_rls_session() as session:
        flagged = await session.execute(
            update(MarketOrder)
            .where(
                MarketOrder.id.in_(order_ids),
                MarketOrder.status.in_(("pending", "closed")),
                MarketOrder.next_query_at == lease_until,
            )
            .values(status="closed", next_query_at=None, review_reason="unresolved_trade")
            .returning(MarketOrder.id)
        )
        ids = flagged.scalars().all()
        if ids:
            await session.commit()
            logger.error("[Markets] Trades unresolved after 24 hours order_ids=%s", ids)


async def reconcile_batch() -> None:
    """Process a bounded set, isolating settlement failures to one order."""
    now = utc_now_naive()
    lease_until = now + _RETRY_DELAY
    async with system_rls_session() as session:
        batch = await _claim_due_orders(session, now, lease_until)
    if not batch:
        return
    cfg = await asyncio.to_thread(load_alipay_config)
    if cfg is None:
        logger.error("[Markets] Cannot reconcile open trades without Alipay configuration")
    else:
        for order_id, merchant_no, _ in batch:
            try:
                body = await asyncio.to_thread(query_trade_by_out_trade_no, cfg, merchant_no)
                async with system_rls_session() as session:
                    await fulfill_pending_order_from_query(
                        session, order_id, merchant_no, cfg, body, lease_until=lease_until
                    )
            except DATABASE_ERRORS:
                logger.exception("[Markets] Trade reconciliation failed order_id=%s", order_id)
    overdue = [order_id for order_id, _, created in batch if created <= now - _REVIEW_AFTER]
    if overdue:
        await _flag_unresolved(overdue, lease_until)


async def run_payment_reconciliation() -> None:
    """Check due trades while either checkout is enabled, including after a hot reload."""
    while True:
        await asyncio.sleep(30)
        if not (config.FEATURE_MARKETS or config.FEATURE_THINKING_COINS):
            continue
        if is_db_restore_in_progress():
            continue
        try:
            await reconcile_batch()
        except DatabaseRestoreInProgress:
            continue
        except DATABASE_ERRORS as exc:
            log_database_loop_failure(
                logger,
                _OUTAGE_KEY,
                "[Markets] Reconciliation deferred; database unreachable",
                "[Markets] Reconciliation batch failed",
                exc,
            )
        else:
            log_transient_recovery(
                logger,
                _OUTAGE_KEY,
                "[Markets] Reconciliation recovered",
            )
