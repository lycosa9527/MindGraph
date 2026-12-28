"""Checkout routing, feature flags and provider confirmation without live I/O."""

from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.markets import MarketListing, MarketOrder, MarketSubscription
from repositories.markets_repo import MarketListingRepository, MarketOrderRepository
from routers.features.markets import helpers
from routers.features.markets.router import (
    SubscriptionIntentBody,
    cancel_subscription,
    get_order,
    pay_order,
    sign_subscription,
    subscription_intent,
)
from services.markets.alipay_common import utc_now_naive
from services.markets.alipay_settings import AlipayEnvConfig
from services.markets.checkout import CASHIER_WINDOW

_ROUTES = "routers.features.markets.router"
_CONFIG = AlipayEnvConfig("app", "unused", "unused", True, "https://example.org", "", "", seller_id="seller")


@pytest.fixture(name="checkout")
def _checkout(monkeypatch: pytest.MonkeyPatch) -> MarketOrder:
    """A stored quote independent of today's product settings."""
    monkeypatch.setattr(helpers, "config", SimpleNamespace(FEATURE_MARKETS=False, FEATURE_THINKING_COINS=True))
    routes = import_module(_ROUTES)
    monkeypatch.setattr(routes, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(routes, "load_alipay_config", Mock(return_value=_CONFIG))
    order = MarketOrder(
        id=10,
        listing_id=4,
        user_id=2,
        listing=MarketListing(id=4, listing_kind="thinking_coin_topup", title="Pack", price_minor=2990),
        status="pending",
        created_at=utc_now_naive() - timedelta(minutes=5),
        out_trade_no="order10",
        amount_minor=1990,
        currency="CNY",
        granted_coins=500,
    )
    monkeypatch.setattr(MarketOrderRepository, "get_for_buyer", AsyncMock(return_value=order))
    return order


def test_coin_checkout_does_not_enable_catalog(checkout: MarketOrder) -> None:
    """Coin checkout and market sales have separate product flags."""
    helpers.require_checkout_enabled(checkout)
    with pytest.raises(HTTPException) as error:
        helpers.require_markets_enabled()
    assert error.value.status_code == 404
    checkout.listing.listing_kind = "course"
    with pytest.raises(HTTPException):
        helpers.require_checkout_enabled(checkout)


@pytest.mark.asyncio
async def test_page_pay_uses_frozen_order(checkout: MarketOrder) -> None:
    """Neither the advertised coins nor the deadline change on a retry."""
    db = AsyncMock(spec=AsyncSession)
    with patch(f"{_ROUTES}.build_page_pay_form_html", return_value="<form></form>") as build:
        response = await pay_order(checkout.id, None, db, User(id=2))
    assert response.headers["Cache-Control"] == "no-store"
    args = build.call_args.kwargs
    assert args["subject"] == "思维币 500" and args["total_amount_yuan"] == "19.90"
    assert args["expires_at"].replace(tzinfo=None) == checkout.created_at + CASHIER_WINDOW
    assert "/thinking-coins/upgrade?alipay=return&tab=personal&order_id=10" in args["return_url"]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["template", "course"])
async def test_catalog_checkout_returns_to_mindgraph(
    checkout: MarketOrder, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """Catalog checkout and the Alipay webhook target different, direct routes."""
    monkeypatch.setattr(helpers, "config", SimpleNamespace(FEATURE_MARKETS=True, FEATURE_THINKING_COINS=False))
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://shop.example.com")
    checkout.listing.listing_kind = kind
    checkout.listing.slug = "lesson"
    checkout.listing.is_active = True
    with patch(f"{_ROUTES}.build_page_pay_form_html", return_value="<form></form>") as build:
        await pay_order(checkout.id, None, AsyncMock(spec=AsyncSession), User(id=2))
    args = build.call_args.kwargs
    assert args["return_url"] == "https://shop.example.com/mindgraph?alipay=return&order_id=10"
    assert args["notify_url"] == "https://example.org/api/markets/payments/alipay/notify"


@pytest.mark.asyncio
async def test_expired_checkout_never_reopens(checkout: MarketOrder) -> None:
    """An old pending checkout cannot obtain a new cashier form."""
    checkout.created_at = utc_now_naive() - CASHIER_WINDOW
    db = AsyncMock(spec=AsyncSession)
    db.execute.return_value = Mock()
    with patch(f"{_ROUTES}.build_page_pay_form_html") as build, pytest.raises(HTTPException) as error:
        await pay_order(checkout.id, None, db, User(id=2))
    assert error.value.status_code == 410
    build.assert_not_called()
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_payment_not_announced_on_rollback(checkout: MarketOrder) -> None:
    """Gateway success is not wallet success until persistence succeeds."""
    db = AsyncMock(spec=AsyncSession)
    response = Response()
    with (
        patch(
            f"{_ROUTES}.query_trade_by_out_trade_no", return_value={"code": "10000", "trade_status": "TRADE_SUCCESS"}
        ),
        patch(f"{_ROUTES}.fulfill_pending_order_from_query", side_effect=ValueError("credit failed")),
    ):
        result = await get_order(checkout.id, response, None, db, User(id=2))
    assert result.status == result.alipay_state == "pending"
    db.rollback.assert_awaited_once()


@pytest.fixture(name="subscription_db")
def _subscription_db(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """A catalog-enabled deployment with a single pending subscription."""
    monkeypatch.setattr(helpers, "config", SimpleNamespace(FEATURE_MARKETS=True))
    monkeypatch.delenv("ALIPAY_RECURRING_COLLECTION_ENABLED", raising=False)
    routes = import_module(_ROUTES)
    monkeypatch.setattr(routes, "check_endpoint_rate_limit", AsyncMock())
    monkeypatch.setattr(routes, "load_alipay_config", Mock(return_value=_CONFIG))
    listing = MarketListing(id=4, listing_kind="subscription_plan", price_minor=1990, currency="CNY")
    monkeypatch.setattr(MarketListingRepository, "get_sellable", AsyncMock(return_value=listing))
    db = AsyncMock(spec=AsyncSession)
    db.get.return_value = MarketSubscription(
        id=5, user_id=2, listing_id=4, listing=listing, status="pending", created_at=utc_now_naive()
    )
    return db


@pytest.mark.asyncio
async def test_collector_opt_in_does_not_block_cancellation(subscription_db: AsyncMock) -> None:
    """Without a collector no new mandates may be signed, but buyers can still cancel."""
    user = User(id=2)
    with pytest.raises(HTTPException) as intent:
        await subscription_intent(SubscriptionIntentBody(listing_id=4), None, subscription_db, user)
    with pytest.raises(HTTPException) as sign:
        await sign_subscription(5, None, subscription_db, user)
    assert intent.value.status_code == sign.value.status_code == 404
    subscription_db.get.assert_not_awaited()
    result = await cancel_subscription(5, None, subscription_db, user)
    assert result.status == "cancelled"


@pytest.mark.asyncio
@pytest.mark.parametrize(("error", "code"), [(ValueError(), 409), (RuntimeError(), 502)])
async def test_subscription_sign_failure(
    subscription_db: AsyncMock, monkeypatch: pytest.MonkeyPatch, error: Exception, code: int
) -> None:
    """Distinguish invalid local terms from an unavailable Alipay gateway."""
    monkeypatch.setenv("ALIPAY_RECURRING_COLLECTION_ENABLED", "true")
    with patch(f"{_ROUTES}.build_agreement_sign_form_html", side_effect=error), pytest.raises(HTTPException) as failure:
        await sign_subscription(5, None, subscription_db, User(id=2))
    assert failure.value.status_code == code
    subscription_db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_rechecks_agreement_after_remote_call(subscription_db: AsyncMock) -> None:
    """A successful unsign for one mandate cannot cancel a different one."""
    sub = subscription_db.get.return_value
    sub.alipay_agreement_id = "first"
    subscription_db.refresh.side_effect = lambda *_args, **_kwargs: setattr(sub, "alipay_agreement_id", "second")
    with patch(f"{_ROUTES}.unsign_agreement") as unsign, pytest.raises(HTTPException) as failure:
        await cancel_subscription(5, None, subscription_db, User(id=2))
    unsign.assert_called_once_with(cfg=_CONFIG, agreement_no="first")
    subscription_db.refresh.assert_awaited_once_with(sub, with_for_update=True)
    assert failure.value.status_code == 409
    assert sub.status == "pending"
