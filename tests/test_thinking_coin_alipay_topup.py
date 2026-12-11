"""Thinking-coin Alipay top-up rate and one-time credit."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from services.auth.thinking_coin import alipay_topup as topup
from services.auth.thinking_coin.plan_catalog import CoinPlan, PlanUnavailableError
from services.markets.alipay_common import markets_return_url
from services.markets.notify_process import fulfill_pending_order_from_query


def test_pack_price_is_nine_yuan_ninety_for_two_hundred_coins() -> None:
    """The only new quote is 9.9 yuan for 200 coins."""
    assert topup.PACK_PRICE_MINOR == 990
    assert topup.PACK_COINS == 200
    assert topup.coins_for_amount_minor(990) == 200


def test_legacy_whole_yuan_orders_keep_their_rate() -> None:
    """Orders already sent at the old test rate are not repriced."""
    assert topup.coins_for_amount_minor(100) == 100
    assert topup.coins_for_amount_minor(500) == 500
    with pytest.raises(ValueError):
        topup.coins_for_amount_minor(0)
    with pytest.raises(ValueError):
        topup.coins_for_amount_minor(10100)


def test_return_url_opens_personal_tab() -> None:
    """Paid buyers land back on the personal tab."""
    url = markets_return_url(
        "https://mg.example.com",
        order_id=9,
        return_path=topup.TOPUP_RETURN_PATH,
        extra_query={"tab": "personal"},
    )
    assert url == ("https://mg.example.com/thinking-coins/upgrade?alipay=return&tab=personal&order_id=9")


@pytest.mark.asyncio
async def test_credit_skips_when_order_already_credited() -> None:
    """A second notify for the same order does not credit again."""
    db = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=7)))
    order = MagicMock(id=3, user_id=1, amount_minor=100)

    credited = await topup.credit_paid_topup_order(db, order)

    assert credited == 0


@pytest.mark.asyncio
async def test_credit_uses_persistent_balance(monkeypatch: pytest.MonkeyPatch) -> None:
    """Purchased coins are not tagged as same-day check-in rewards."""
    db = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None)))
    captured: dict[str, object] = {}

    async def fake_credit(
        _db: object,
        user_id: int,
        amount: int,
        reason: str,
        *,
        ref_type: str | None = None,
        ref_id: str | None = None,
        daily: bool = False,
    ) -> int:
        captured.update(
            user_id=user_id,
            amount=amount,
            reason=reason,
            ref_type=ref_type,
            ref_id=ref_id,
            daily=daily,
        )
        return amount

    monkeypatch.setattr(topup, "credit_wallet", fake_credit)
    order = MagicMock(id=8, user_id=9, amount_minor=100)

    credited = await topup.credit_paid_topup_order(db, order)

    assert credited == 100
    assert captured["daily"] is False
    assert captured["reason"] == "alipay_purchase"
    assert captured["ref_type"] == "market_order"
    assert captured["ref_id"] == "8"


@pytest.mark.asyncio
async def test_credit_uses_the_coins_frozen_on_the_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """A 19.9 yuan order credits the checkout snapshot, not the 9.9 yuan pack."""
    db = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None)))
    captured: dict[str, object] = {}

    async def fake_credit(
        _db: object,
        user_id: int,
        amount: int,
        reason: str,
        *,
        ref_type: str | None = None,
        ref_id: str | None = None,
        daily: bool = False,
    ) -> int:
        captured["amount"] = amount
        captured["user_id"] = user_id
        captured["reason"] = reason
        captured["ref_type"] = ref_type
        captured["ref_id"] = ref_id
        captured["daily"] = daily
        return amount

    monkeypatch.setattr(topup, "credit_wallet", fake_credit)
    listing = MagicMock(price_minor=1990, extra_json={"coins": 200})
    order = MagicMock(id=8, user_id=9, amount_minor=1990, granted_coins=500, listing=listing)

    credited = await topup.credit_paid_topup_order(db, order)

    assert credited == 500
    assert captured["amount"] == 500


def test_open_checkout_is_reused_and_an_old_one_is_closed() -> None:
    """A second click inside 15 minutes keeps the same order. An older one is closed."""
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    fresh = MagicMock(
        listing_id=4,
        amount_minor=1990,
        granted_coins=500,
        status="pending",
        created_at=now - timedelta(minutes=2),
    )
    newer = MagicMock(
        listing_id=4,
        amount_minor=1990,
        granted_coins=500,
        status="pending",
        created_at=now - timedelta(minutes=1),
    )
    stale = MagicMock(
        listing_id=4,
        amount_minor=1990,
        granted_coins=500,
        status="pending",
        created_at=now - timedelta(minutes=16),
    )
    other = MagicMock(
        listing_id=4,
        amount_minor=1990,
        granted_coins=200,
        status="pending",
        created_at=now - timedelta(minutes=3),
    )

    reused = topup.choose_reusable_topup(
        [stale, fresh, other, newer],
        listing_id=4,
        price_minor=1990,
        coins=500,
        now=now,
    )

    assert reused is newer
    assert newer.status == "pending"
    assert stale.status == "closed"
    assert fresh.status == "closed"
    assert other.status == "pending"


@pytest.mark.asyncio
async def test_trade_query_closed_persists_on_the_order() -> None:
    """TRADE_CLOSED is stored. A buyer who has not opened the cashier stays pending."""
    closed = MagicMock(status="pending", out_trade_no="MG1")
    session = AsyncMock()
    result = await fulfill_pending_order_from_query(
        session,
        closed,
        MagicMock(),
        {"code": "10000", "trade_status": "TRADE_CLOSED"},
        have_query=True,
    )
    assert result.status == "closed"
    session.commit.assert_awaited()

    waiting = MagicMock(status="pending", out_trade_no="MG2")
    quiet = AsyncMock()
    result = await fulfill_pending_order_from_query(
        quiet,
        waiting,
        MagicMock(),
        {"code": "40004", "sub_code": "ACQ.TRADE_NOT_EXIST"},
        have_query=True,
    )
    assert result.status == "pending"
    quiet.commit.assert_not_awaited()


class _Nested:
    """Stand-in for a SQLAlchemy savepoint."""

    async def __aenter__(self) -> "_Nested":
        return self

    async def __aexit__(self, *_args: object) -> bool:
        return False


class _Session:
    """Session that records an insert without a database."""

    def begin_nested(self) -> _Nested:
        """Open a savepoint."""
        return _Nested()

    def add(self, _row: object) -> None:
        """Accept a pending row."""
        return None

    async def flush(self) -> None:
        """Pretend the insert succeeded."""
        return None


def _fake_session() -> AsyncSession:
    """The listing helpers only open a savepoint on this stand-in."""
    return cast(AsyncSession, _Session())


def _pack_plan() -> CoinPlan:
    """The published default pack: 9.9 yuan for 200 coins."""
    return CoinPlan("pack", "思维币加油包", "到账", 990, 200, True)


@pytest.mark.asyncio
async def test_default_pack_leaves_the_one_yuan_listing(monkeypatch: pytest.MonkeyPatch) -> None:
    """The 1-yuan test SKU keeps its price. The 9.9 yuan pack is a new row."""
    legacy = MagicMock(slug="thinking-coin-topup", listing_kind="thinking_coin_topup", price_minor=100, title="思维币")
    rows = {"thinking-coin-topup": legacy}

    async def by_slug(_session: object, slug: str) -> object | None:
        return rows.get(slug)

    monkeypatch.setattr(topup, "_listing_by_slug", by_slug)
    listing = await topup.ensure_plan_listing(_fake_session(), _pack_plan())

    assert listing.slug == "tc-pack-990-200"
    assert listing.price_minor == 990
    assert legacy.price_minor == 100
    assert legacy.title == "思维币"


@pytest.mark.asyncio
async def test_later_pack_purchase_reuses_the_split_listing(monkeypatch: pytest.MonkeyPatch) -> None:
    """A second purchase uses the 9.9 yuan row and still does not reprice the test SKU."""
    legacy = MagicMock(slug="thinking-coin-topup", listing_kind="thinking_coin_topup", price_minor=100, title="思维币")
    pack_row = MagicMock(slug="tc-pack-990-200", listing_kind="thinking_coin_topup", price_minor=990)
    rows = {"thinking-coin-topup": legacy, "tc-pack-990-200": pack_row}

    async def by_slug(_session: object, slug: str) -> object | None:
        return rows.get(slug)

    monkeypatch.setattr(topup, "_listing_by_slug", by_slug)
    listing = await topup.ensure_plan_listing(_fake_session(), _pack_plan())

    assert listing is pack_row
    assert legacy.price_minor == 100
    assert pack_row.extra_json == {"coins": 200, "plan": "pack"}


@pytest.mark.asyncio
async def test_price_slug_conflict_stays_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """A custom plan whose slug already holds another price is still refused."""
    occupied = MagicMock(slug="tc-pack-1990-300", listing_kind="thinking_coin_topup", price_minor=100)

    async def by_slug(_session: object, slug: str) -> object | None:
        if slug == "tc-pack-1990-300":
            return occupied
        return None

    monkeypatch.setattr(topup, "_listing_by_slug", by_slug)
    plan = CoinPlan("pack", "加油", "到账", 1990, 300, True)
    with pytest.raises(PlanUnavailableError):
        await topup.ensure_plan_listing(_fake_session(), plan)
    assert occupied.price_minor == 100
