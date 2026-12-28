"""Payment concurrency and rollback tests in an isolated PostgreSQL cluster."""

import asyncio
import base64
import os
import runpy
import shutil
import subprocess
import sys
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import FastAPI
from sqlalchemy import Connection, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from alembic.migration import MigrationContext
from alembic.operations import Operations
from config.database import get_async_db
from models.domain.markets import MarketEntitlement, MarketListing, MarketOrder, MarketPayment, MarketSubscription
from models.domain.registry import Base
from models.domain.thinking_coin import ThinkingCoinLedger, ThinkingCoinWallet
from repositories.markets_repo import MarketListingRepository, MarketOrderRepository
from routers.features.markets import router as markets_router
from services.auth.thinking_coin.alipay_topup import create_topup_order
from services.infrastructure.http import feature_gate
from services.markets import notify_process, reconciliation
from services.markets.alipay_certs import public_key_one_line
from services.markets.alipay_common import add_billing_period, utc_now_naive
from services.markets.alipay_settings import AlipayEnvConfig
from services.markets.checkout import close_expired_orders, open_checkout
from services.markets.notify_process import apply_trade_notify, fulfill_pending_order_from_query

_ROOT = Path(__file__).resolve().parents[1]
_CONFIG = AlipayEnvConfig("app", "unused", "unused", True, "https://example.org", "", "", seller_id="seller")
_Sessions = async_sessionmaker[AsyncSession]


def _schema(connection: Connection) -> None:
    """Exercise existing-schema and fresh-schema paths without any app database."""
    assert not connection.scalar(text("SELECT to_regclass('users')"))
    connection.execute(text("CREATE TABLE users (id integer PRIMARY KEY)"))
    connection.execute(text("INSERT INTO users VALUES (1), (2), (3)"))
    coin_tables = ("thinking_coin_ledger", "thinking_coin_wallets", "thinking_coin_settings")
    tables = [t for name, t in Base.metadata.tables.items() if name.startswith("market_") or name in coin_tables]
    Base.metadata.create_all(connection, tables=tables)
    migration = runpy.run_path(str(_ROOT / "alembic/versions/rev_0194_market_payment_reconciliation.py"))
    with Operations.context(MigrationContext.configure(connection)):
        migration["upgrade"]()
        migration["downgrade"]()
        migration["upgrade"]()


async def _checkout(sessions: _Sessions) -> MarketOrder:
    async with sessions() as db:
        return await create_topup_order(db, user_id=1)


def _receipt(merchant_no: str, trade_no: str) -> dict[str, str]:
    return {
        "app_id": "app",
        "seller_id": "seller",
        "code": "10000",
        "trade_status": "TRADE_SUCCESS",
        "trade_no": trade_no,
        "out_trade_no": merchant_no,
        "notify_id": f"notify-{trade_no}",
        "total_amount": "9.90",
    }


async def _notify(sessions: _Sessions, receipt: dict[str, str]) -> str:
    async with sessions() as db:
        return await apply_trade_notify(db, receipt, _CONFIG)


async def _race_settlement(sessions: _Sessions) -> None:
    orders = await asyncio.gather(*(_checkout(sessions) for _ in range(5)))
    assert len({order.id for order in orders}) == 1
    order = orders[0]
    receipt = _receipt(order.out_trade_no, "T1")
    async with sessions() as db:
        assert await MarketListingRepository(db).get_sellable(order.listing_id) is None
        assert await MarketOrderRepository(db).get_for_buyer(order.id, 2) is None
        stale = await db.get(MarketOrder, order.id)
        assert stale and stale.status == "pending"
        await fulfill_pending_order_from_query(
            db, stale.id, stale.out_trade_no, _CONFIG, dict(receipt, out_trade_no="wrong")
        )
        assert stale.status == "pending"
        await db.commit()

        async def query_as_buyer() -> None:
            # End this request even when a callback won and the query made no changes.
            await fulfill_pending_order_from_query(db, stale.id, stale.out_trade_no, _CONFIG, receipt)
            await db.commit()

        results = await asyncio.gather(
            _notify(sessions, receipt),
            _notify(sessions, dict(receipt, notify_id="retry")),
            query_as_buyer(),
        )
        assert results[:2] == ["success", "success"]
        assert stale.status == "paid"
        assert await db.scalar(select(func.count()).select_from(MarketPayment)) == 1
        assert await db.scalar(select(func.count()).select_from(ThinkingCoinLedger)) == 1
        assert await db.scalar(select(ThinkingCoinWallet.balance)) == 200
        assert await db.scalar(select(func.count()).select_from(MarketEntitlement)) == 0
    assert await _notify(sessions, dict(receipt, trade_no="conflict")) == "fail"
    assert await _notify(sessions, dict(receipt, total_amount="9.91")) == "fail"
    assert await _notify(sessions, dict(receipt, trade_status="TRADE_CLOSED")) == "success"
    async with sessions() as db:
        settled = await db.get(MarketOrder, order.id)
        assert settled and settled.status == "paid" and settled.review_reason == "refund"


async def _recover_expired(sessions: _Sessions) -> None:
    order = await _checkout(sessions)
    receipt = _receipt(order.out_trade_no, "T2")
    assert await _notify(sessions, dict(receipt, trade_no="T1")) == "fail"
    with patch.object(notify_process, "credit_paid_topup_order", side_effect=ValueError("wallet unavailable")):
        with pytest.raises(ValueError, match="wallet unavailable"):
            await _notify(sessions, receipt)
    async with sessions() as db:
        row = await db.get(MarketOrder, order.id)
        assert row and row.status == "pending" and row.payment is None
        row.created_at = utc_now_naive() - timedelta(minutes=20)
        row.next_query_at = utc_now_naive() - timedelta(minutes=1)
        await db.commit()
        await close_expired_orders(db, 1)
        await db.refresh(row)
        assert row.status == "closed"
    with (
        patch.object(reconciliation, "system_rls_session", sessions),
        patch.object(reconciliation, "load_alipay_config", return_value=_CONFIG),
        patch.object(reconciliation, "query_trade_by_out_trade_no", return_value=receipt) as query,
    ):
        await asyncio.gather(reconciliation.reconcile_batch(), reconciliation.reconcile_batch())
        query.assert_called_once_with(_CONFIG, order.out_trade_no)
    async with sessions() as db:
        settled = await db.get(MarketOrder, order.id)
        assert settled and settled.status == "paid" and settled.next_query_at is None
        assert await db.scalar(select(ThinkingCoinWallet.balance)) == 400


async def _race_renewals(sessions: _Sessions) -> None:
    initial = utc_now_naive() + timedelta(days=10)
    async with sessions() as db:
        listing = MarketListing(
            listing_kind="subscription_plan",
            slug="monthly",
            price_minor=1990,
            title="Monthly",
            extra_json={"interval": "year"},
        )
        db.add(listing)
        await db.flush()
        sub = MarketSubscription(
            listing_id=listing.id,
            user_id=1,
            status="active",
            current_period_end=initial,
            alipay_agreement_id="agreement",
            agreed_price_minor=990,
            agreed_interval="month",
        )
        db.add(sub)
        await db.commit()
        catalog = MarketListingRepository(db)
        assert not await catalog.list_active(listing_kind="subscription_plan")
        assert await catalog.list_active(include_subscriptions=True, listing_kind="subscription_plan") == [listing]
        with pytest.raises(IntegrityError, match="uq_market_subscriptions_open"):
            async with db.begin_nested():
                db.add(MarketSubscription(user_id=1, listing_id=listing.id, status="pending"))
                await db.flush()
        db.add(MarketSubscription(user_id=1, listing_id=listing.id, status="cancelled"))
        await db.commit()
    first = dict(_receipt("renewal-1", "T3"), agreement_no="agreement")
    second = dict(_receipt("renewal-2", "T4"), agreement_no="agreement")
    results = await asyncio.gather(*(_notify(sessions, event) for event in (first, first, second)))
    assert results == ["success"] * 3
    assert await _notify(sessions, dict(first, total_amount="19.90")) == "fail"
    expected = add_billing_period(add_billing_period(initial, "month"), "month")
    async with sessions() as db:
        assert (
            await db.scalar(select(MarketSubscription.current_period_end).where(MarketSubscription.id == sub.id))
            == expected
        )
        assert await db.scalar(select(MarketEntitlement.expires_at)) == expected
        assert await db.scalar(select(func.count()).select_from(MarketPayment)) == 4


async def _check_access_and_expiry(sessions: _Sessions) -> None:
    async with sessions() as db:
        course = MarketListing(
            listing_kind="course", slug="course", price_minor=990, title="Course", extra_json={"access_days": 7}
        )
        demo = MarketListing(listing_kind="course", slug="demo-course", price_minor=990, title="Demo")
        db.add_all([course, demo])
        await db.flush()
        assert await MarketListingRepository(db).get_sellable(demo.id) is None
        order = MarketOrder(
            user_id=2,
            listing_id=course.id,
            status="pending",
            amount_minor=990,
            currency="CNY",
            access_days=30,
            out_trade_no="course1",
            created_at=utc_now_naive() - timedelta(minutes=20),
        )
        db.add(order)
        await db.commit()
        assert await _notify(sessions, _receipt("course1", "T5")) == "success"
        await close_expired_orders(db, 2)
        await fulfill_pending_order_from_query(
            db, order.id, order.out_trade_no, _CONFIG, dict(_receipt("course1", "T5"), trade_status="TRADE_CLOSED")
        )
        assert order.status == "paid" and order.paid_at
        expiry = await db.scalar(select(MarketEntitlement.expires_at).where(MarketEntitlement.user_id == 2))
        assert expiry == order.paid_at + timedelta(days=30)
        first, created = await open_checkout(db, user_id=2, listing=course, access_days=0)
        assert created
        repeat, created = await open_checkout(db, user_id=2, listing=course, access_days=0)
        assert not created and first.id == repeat.id
        changed, created = await open_checkout(db, user_id=2, listing=course, access_days=7)
        assert created and changed.id != first.id


async def _check_quote_reuse(sessions: _Sessions) -> None:
    """Older duplicates expire, while another offer for the same price stays independent."""
    newest = await _checkout(sessions)
    async with sessions() as db:
        for name, minutes, coins in (("stale", 16, 200), ("duplicate", 2, 200), ("other", 1, 500)):
            db.add(
                MarketOrder(
                    user_id=1,
                    listing_id=newest.listing_id,
                    out_trade_no=name,
                    status="pending",
                    amount_minor=990,
                    granted_coins=coins,
                    created_at=utc_now_naive() - timedelta(minutes=minutes),
                )
            )
        await db.commit()
        reused = await create_topup_order(db, user_id=1)
        assert reused.id == newest.id and reused.created_at == newest.created_at
        states = dict((await db.execute(select(MarketOrder.out_trade_no, MarketOrder.status))).tuples().all())
        assert states["stale"] == states["duplicate"] == "closed"
        assert states["other"] == "pending"


async def _check_gateway_closure(sessions: _Sessions) -> None:
    """A stale success must not credit a trade the gateway already closed or refunded."""
    order = await _checkout(sessions)
    receipt = _receipt(order.out_trade_no, "T6")
    assert await _notify(sessions, dict(receipt, trade_status="TRADE_CLOSED")) == "success"
    async with sessions() as db:
        closed = await fulfill_pending_order_from_query(db, order.id, order.out_trade_no, _CONFIG, receipt)
        assert closed.status == "closed" and closed.gateway_closed_at is not None
        assert closed.review_reason == "payment_after_closure" and closed.payment is None
    refunded = await _checkout(sessions)
    receipt = _receipt(refunded.out_trade_no, "T7")
    async with sessions() as db:
        row = await fulfill_pending_order_from_query(
            db, refunded.id, refunded.out_trade_no, _CONFIG, dict(receipt, refund_amount="1.00")
        )
        assert row.status == "closed" and row.review_reason == "refund"
        assert await _notify(sessions, receipt) == "fail"
        assert await db.scalar(select(ThinkingCoinWallet.balance)) == 400


async def _check_reconciliation_outage(sessions: _Sessions) -> None:
    """Unavailable configuration must not retry forever or prematurely close fresh orders."""
    order = await _checkout(sessions)
    async with sessions() as db:
        fresh = await create_topup_order(db, user_id=2)
        row = await db.get(MarketOrder, order.id)
        assert row
        row.created_at = utc_now_naive() - timedelta(hours=25)
        prior_lease = utc_now_naive()
        row.next_query_at = fresh.next_query_at = prior_lease
        await db.commit()
        with (
            patch.object(reconciliation, "system_rls_session", sessions),
            patch.object(reconciliation, "load_alipay_config", return_value=None),
            patch.object(reconciliation, "query_trade_by_out_trade_no") as query,
        ):
            await reconciliation.reconcile_batch()
            query.assert_not_called()
        await db.refresh(row)
        assert row.status == "closed" and row.review_reason == "unresolved_trade"
        assert row.next_query_at is None and row.gateway_closed_at is None
        await db.refresh(fresh)
        next_query = fresh.next_query_at
        assert fresh.status == "pending" and next_query is not None and next_query > prior_lease
        await fulfill_pending_order_from_query(
            db, fresh.id, fresh.out_trade_no, _CONFIG, _receipt(fresh.out_trade_no, "T9"), lease_until=prior_lease
        )
        assert fresh.status == "pending" and fresh.payment is None
    assert await _notify(sessions, _receipt(order.out_trade_no, "T8")) == "success"


async def _check_signed_callback(sessions: _Sessions) -> None:
    """A signed HTTP delivery and its retry must make exactly one payment and credit."""
    async with sessions() as db:
        order = await create_topup_order(db, user_id=3)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    cfg = replace(_CONFIG, alipay_public_key=public_key_one_line(key.public_key()))
    fields = _receipt(order.out_trade_no, "T-http")
    message = "&".join(f"{name}={fields[name]}" for name in sorted(fields))
    signature = key.sign(message.encode(), padding.PKCS1v15(), hashes.SHA256())
    fields.update(sign_type="RSA2", sign=base64.b64encode(signature).decode("ascii"))

    async def payment_db() -> AsyncIterator[AsyncSession]:
        """Keep settlement confined to the disposable cluster."""
        async with sessions() as session:
            yield session

    app = FastAPI()
    app.include_router(markets_router)
    app.middleware("http")(feature_gate.feature_flag_gate)
    app.dependency_overrides[get_async_db] = payment_db
    flags = SimpleNamespace(FEATURE_MARKETS=False, FEATURE_THINKING_COINS=True)
    url = "/api/markets/payments/alipay/notify"
    with (
        patch.object(feature_gate, "config", flags),
        patch("routers.features.markets.helpers.config", flags),
        patch("routers.features.markets.router.load_alipay_config", return_value=cfg),
    ):
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://test") as client:
            invalid = await client.post(url, data=dict(fields, notify_id="altered"))
            assert invalid.status_code == 200 and invalid.text == "fail"
            for _ in range(2):
                result = await client.post(url, data=fields)
                assert result.status_code == 200 and result.text == "success"
    async with sessions() as db:
        assert await db.scalar(select(func.count(MarketPayment.id)).where(MarketPayment.order_id == order.id)) == 1
        assert await db.scalar(select(func.count(ThinkingCoinLedger.id)).where(ThinkingCoinLedger.user_id == 3)) == 1
        assert await db.scalar(select(ThinkingCoinWallet.balance).where(ThinkingCoinWallet.user_id == 3)) == 200


async def _exercise_cluster() -> None:
    assert os.environ.get("PAYMENT_TEST_CLUSTER") == "isolated" and os.environ.get("PGPORT")
    engine = create_async_engine("postgresql+psycopg://", connect_args={"options": "-c lock_timeout=5s"})
    try:
        async with engine.begin() as connection:
            await connection.run_sync(_schema)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        with patch.object(notify_process, "verify_async_notify", return_value=True):
            await _race_settlement(sessions)
            await _recover_expired(sessions)
            await _race_renewals(sessions)
            await _check_access_and_expiry(sessions)
            await _check_quote_reuse(sessions)
            await _check_gateway_closure(sessions)
            await _check_reconciliation_outage(sessions)
        await _check_signed_callback(sessions)
    finally:
        await engine.dispose()


def test_market_payment_transactions() -> None:
    """Duplicate checkouts, query/notify races, recovery, rollback, and renewal serialization."""
    runner = shutil.which("pg_virtualenv")
    if not runner or os.geteuid() == 0:
        pytest.skip("Requires pg_virtualenv and a non-root Linux user")
    env = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
    env.update(PAYMENT_TEST_CLUSTER="isolated", DATABASE_URL="postgresql+psycopg://")
    result = subprocess.run(
        [runner, "-t", sys.executable, "-m", "tests.test_markets_postgres"],
        env=env,
        cwd=_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr[-3000:] or result.stdout[-1500:]


if __name__ == "__main__":
    asyncio.run(_exercise_cluster())
