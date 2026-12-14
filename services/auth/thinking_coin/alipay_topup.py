"""Alipay checkout for a published thinking-coin plan.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from typing import Final

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import object_session

from models.domain.markets import MarketListing, MarketOrder
from models.domain.thinking_coin import ThinkingCoinLedger
from services.auth.thinking_coin.plan_catalog import (
    DEFAULT_PACK_COINS,
    DEFAULT_PACK_PRICE_MINOR,
    CoinPlan,
    PlanUnavailableError,
    listing_slug_for,
    load_published_plans,
    price_listing_slug,
)
from services.auth.thinking_coin.wallet_service import credit_wallet
from services.markets.checkout import open_checkout
from utils.auth.thinking_coin_config import LEDGER_ALIPAY_PURCHASE

logger = logging.getLogger(__name__)

THINKING_COIN_TOPUP_KIND: Final[str] = "thinking_coin_topup"
TOPUP_RETURN_PATH: Final[str] = "/thinking-coins/upgrade"
LEDGER_REF_TYPE: Final[str] = "market_order"
_LEGACY_COINS_PER_YUAN: Final[int] = 100
_LEGACY_YUAN_MAX: Final[int] = 100


def coins_for_amount_minor(amount_minor: int) -> int:
    """Coins for a stored order amount.

    Only for historical orders without a stored coin count. New orders always
    use the published quote frozen at checkout.
    """
    if amount_minor == DEFAULT_PACK_PRICE_MINOR:
        return DEFAULT_PACK_COINS
    if amount_minor <= 0 or amount_minor % 100 != 0:
        raise ValueError("thinking coin topup amount is not the pack price")
    yuan = amount_minor // 100
    if yuan < 1 or yuan > _LEGACY_YUAN_MAX:
        raise ValueError("thinking coin topup amount is not the pack price")
    return yuan * _LEGACY_COINS_PER_YUAN


def _positive_coins(value: object) -> int | None:
    """A coin count stored on an order or listing, or None when it is absent."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def coins_promised_on_order(order: MarketOrder) -> int | None:
    """Coins frozen at checkout, else the listing snapshot, else the legacy rate.

    ``None`` means this amount has no rate. Callers that credit must not invent one.
    """
    if order.granted_coins is not None:
        return _positive_coins(order.granted_coins)
    listing = order.listing
    stored = coins_from_listing(listing)
    amount = int(order.amount_minor)
    price = getattr(listing, "price_minor", None)
    if stored is not None and isinstance(price, int) and not isinstance(price, bool) and price == amount:
        return stored
    try:
        return coins_for_amount_minor(amount)
    except ValueError:
        return None


def coins_from_listing(listing: MarketListing | None) -> int | None:
    """Coins snapshotted on the listing when the order was created."""
    if listing is None:
        return None
    extra = getattr(listing, "extra_json", None)
    if not isinstance(extra, dict):
        return None
    return _positive_coins(extra.get("coins"))


def is_thinking_coin_topup_listing(listing: MarketListing | None) -> bool:
    """True when a paid order should credit thinking coins instead of an entitlement."""
    return listing is not None and listing.listing_kind == THINKING_COIN_TOPUP_KIND


def _discard_unpersisted_listing(listing: MarketListing) -> None:
    """Drop a listing whose INSERT was rolled back by a savepoint."""
    session = object_session(listing)
    if session is not None:
        session.expunge(listing)


async def _listing_by_slug(session: AsyncSession, slug: str) -> MarketListing | None:
    return (await session.execute(select(MarketListing).where(MarketListing.slug == slug))).scalar_one_or_none()


def _fill_listing(listing: MarketListing, plan: CoinPlan) -> None:
    """Copy the published quote onto a listing that already has this price."""
    listing.title = plan.name[:200]
    listing.description = f"{plan.price_minor / 100:g} 元 = {plan.coins} 思维币"
    listing.price_minor = plan.price_minor
    listing.currency = "CNY"
    listing.listing_kind = THINKING_COIN_TOPUP_KIND
    listing.extra_json = {"coins": plan.coins, "plan": plan.key}
    listing.is_active = True


def _listing_quote_matches(listing: MarketListing, plan: CoinPlan) -> bool:
    """True when this row can sell the plan without changing what buyers already paid."""
    return (
        listing.listing_kind == THINKING_COIN_TOPUP_KIND
        and int(listing.price_minor) == plan.price_minor
        and coins_from_listing(listing) in (None, plan.coins)
    )


async def _insert_plan_listing(session: AsyncSession, slug: str, plan: CoinPlan) -> MarketListing:
    """Insert the quote. A concurrent insert of the same price is reused."""
    listing = MarketListing(slug=slug)
    _fill_listing(listing, plan)
    try:
        async with session.begin_nested():
            session.add(listing)
            await session.flush()
    except IntegrityError:
        _discard_unpersisted_listing(listing)
        existing = await _listing_by_slug(session, slug)
        if existing is None or not _listing_quote_matches(existing, plan):
            logger.warning(
                "[ThinkingCoin] Listing %s cannot sell plan %s at price %s",
                slug,
                plan.key,
                plan.price_minor,
            )
            raise PlanUnavailableError from None
        _fill_listing(existing, plan)
        return existing
    logger.info("[ThinkingCoin] Created listing %s for plan %s at price %s", slug, plan.key, plan.price_minor)
    return listing


async def ensure_plan_listing(session: AsyncSession, plan: CoinPlan) -> MarketListing:
    """Return the listing for this price. A different price gets a new slug.

    The default pack prefers ``thinking-coin-topup``. The first test checkout
    created that row at 1 yuan. Repricing it would change the snapshot on
    orders already sent, so the 9.9 yuan pack is sold on its own slug.
    """
    for slug in dict.fromkeys((listing_slug_for(plan), price_listing_slug(plan))):
        existing = await _listing_by_slug(session, slug)
        if existing is None:
            return await _insert_plan_listing(session, slug, plan)
        if _listing_quote_matches(existing, plan):
            _fill_listing(existing, plan)
            return existing
    logger.warning("[ThinkingCoin] No matching listing for plan %s", plan.key)
    raise PlanUnavailableError


async def create_topup_order(
    session: AsyncSession,
    *,
    user_id: int,
    plan_key: str = "pack",
) -> MarketOrder:
    """Open a pending Alipay order for one published plan. Coins land after payment.

    A checkout for the same pack that is still inside the cashier window is
    returned again. Older unpaid checkouts are closed so the order list does
    not stay on 待支付 after Alipay has dropped the cashier.
    """
    plans = await load_published_plans(session)
    plan = next((item for item in plans if item.key == plan_key), None)
    if plan is None or not plan.purchasable:
        raise PlanUnavailableError
    listing = await ensure_plan_listing(session, plan)
    order, _ = await open_checkout(session, user_id=user_id, listing=listing, granted_coins=plan.coins)
    return order


async def credit_paid_topup_order(session: AsyncSession, order: MarketOrder) -> int:
    """Credit persistent coins once for a paid top-up. Returns the credited amount."""
    coins = coins_promised_on_order(order)
    if coins is None:
        raise ValueError("Missing or invalid coin quote")
    existing = (
        await session.execute(
            select(ThinkingCoinLedger).where(
                ThinkingCoinLedger.reason == LEDGER_ALIPAY_PURCHASE,
                ThinkingCoinLedger.ref_type == LEDGER_REF_TYPE,
                ThinkingCoinLedger.ref_id == str(order.id),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.user_id != order.user_id or existing.delta != coins:
            raise ValueError("Existing ledger credit does not match the checkout")
        return 0

    await credit_wallet(
        session,
        int(order.user_id),
        coins,
        LEDGER_ALIPAY_PURCHASE,
        ref_type=LEDGER_REF_TYPE,
        ref_id=str(order.id),
        daily=False,
    )
    return coins
