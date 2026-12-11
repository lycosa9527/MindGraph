"""Alipay checkout for a published thinking-coin plan.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Final

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import object_session

from models.domain.markets import MarketListing, MarketOrder
from models.domain.thinking_coin import ThinkingCoinLedger
from services.auth.thinking_coin.plan_catalog import (
    CoinPlan,
    PlanUnavailableError,
    listing_slug_for,
    load_published_plans,
    price_listing_slug,
)
from services.auth.thinking_coin.wallet_service import credit_wallet
from utils.auth.thinking_coin_config import LEDGER_ALIPAY_PURCHASE

logger = logging.getLogger(__name__)

THINKING_COIN_TOPUP_KIND: Final[str] = "thinking_coin_topup"
TOPUP_LISTING_SLUG: Final[str] = "thinking-coin-topup"
PACK_PRICE_MINOR: Final[int] = 990
PACK_COINS: Final[int] = 200
TOPUP_RETURN_PATH: Final[str] = "/thinking-coins/upgrade"
LEDGER_REF_TYPE: Final[str] = "market_order"
_LEGACY_COINS_PER_YUAN: Final[int] = 100
_LEGACY_YUAN_MAX: Final[int] = 100
_CASHIER_WINDOW: Final[timedelta] = timedelta(minutes=15)


def coins_for_amount_minor(amount_minor: int) -> int:
    """Coins for a stored order amount.

    New orders are the pack: 990 fen credits 200 coins. Whole-yuan amounts from
    the previous test checkout still credit 100 coins per yuan so an order
    already sent to Alipay is not repriced.
    """
    if amount_minor == PACK_PRICE_MINOR:
        return PACK_COINS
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


def _as_utc(value: datetime) -> datetime:
    """Compare checkout times that may come back from the database without a zone."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def pending_topup_expired(created_at: datetime, *, now: datetime) -> bool:
    """True once the 15-minute Alipay cashier window has passed."""
    return _as_utc(created_at) <= _as_utc(now) - _CASHIER_WINDOW


def coins_promised_on_order(order: MarketOrder) -> int | None:
    """Coins frozen at checkout, else the listing snapshot, else the legacy rate.

    ``None`` means this amount has no rate. Callers that credit must not invent one.
    """
    granted = _positive_coins(getattr(order, "granted_coins", None))
    if granted is not None:
        return granted
    listing = getattr(order, "listing", None)
    stored = coins_from_listing(listing)
    amount = int(order.amount_minor)
    price = getattr(listing, "price_minor", None)
    if stored is not None and isinstance(price, int) and not isinstance(price, bool) and price == amount:
        return stored
    try:
        return coins_for_amount_minor(amount)
    except ValueError:
        return None


def _coins_for_paid_order(order: MarketOrder) -> int:
    """Coins to credit. A missing rate is an error, not a guessed pack size."""
    coins = coins_promised_on_order(order)
    if coins is None:
        raise ValueError("thinking coin topup amount is not the pack price")
    return coins


def choose_reusable_topup(
    orders: list[MarketOrder],
    *,
    listing_id: int,
    price_minor: int,
    coins: int,
    now: datetime,
) -> MarketOrder | None:
    """Close checkouts older than the cashier window and reuse the newest open one.

    A reused order keeps its merchant number so the buyer is not sent a second
    charge for the same pack. An order without a coin snapshot is not reused.
    """
    chosen: MarketOrder | None = None
    chosen_at: datetime | None = None
    for order in orders:
        created = order.created_at
        if not isinstance(created, datetime):
            continue
        if pending_topup_expired(created, now=now):
            order.status = "closed"
            continue
        if int(order.listing_id) != listing_id or int(order.amount_minor) != price_minor:
            continue
        if order.granted_coins != coins:
            continue
        opened = _as_utc(created)
        if chosen_at is not None and opened <= chosen_at:
            order.status = "closed"
            continue
        if chosen is not None:
            chosen.status = "closed"
        chosen = order
        chosen_at = opened
    return chosen


def coins_from_listing(listing: MarketListing | None) -> int | None:
    """Coins snapshotted on the listing when the order was created."""
    if listing is None:
        return None
    extra = getattr(listing, "extra_json", None)
    if not isinstance(extra, dict):
        return None
    coins = extra.get("coins")
    if isinstance(coins, bool) or not isinstance(coins, int) or coins <= 0:
        return None
    return coins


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
    return listing.listing_kind == THINKING_COIN_TOPUP_KIND and int(listing.price_minor) == plan.price_minor


def _new_listing(slug: str, plan: CoinPlan) -> MarketListing:
    """A listing row for one published quote."""
    return MarketListing(
        slug=slug,
        listing_kind=THINKING_COIN_TOPUP_KIND,
        title=plan.name[:200],
        description=f"{plan.price_minor / 100:g} 元 = {plan.coins} 思维币",
        price_minor=plan.price_minor,
        currency="CNY",
        extra_json={"coins": plan.coins, "plan": plan.key},
        is_active=True,
    )


async def _insert_plan_listing(session: AsyncSession, slug: str, plan: CoinPlan) -> MarketListing:
    """Insert the quote. A concurrent insert of the same price is reused."""
    listing = _new_listing(slug, plan)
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


async def _sell_on_slug(session: AsyncSession, slug: str, plan: CoinPlan) -> MarketListing:
    """Use the row at this price, or insert it. A different price is refused."""
    existing = await _listing_by_slug(session, slug)
    if existing is not None and _listing_quote_matches(existing, plan):
        _fill_listing(existing, plan)
        return existing
    if existing is not None:
        logger.warning(
            "[ThinkingCoin] Listing %s price=%s cannot sell plan %s at %s",
            slug,
            existing.price_minor,
            plan.key,
            plan.price_minor,
        )
        raise PlanUnavailableError
    return await _insert_plan_listing(session, slug, plan)


async def ensure_plan_listing(session: AsyncSession, plan: CoinPlan) -> MarketListing:
    """Return the listing for this price. A different price gets a new slug.

    The default pack prefers ``thinking-coin-topup``. The first test checkout
    created that row at 1 yuan. Repricing it would change the snapshot on
    orders already sent, so the 9.9 yuan pack is sold on its own slug.
    """
    slug = listing_slug_for(plan)
    existing = await _listing_by_slug(session, slug)
    if existing is not None and _listing_quote_matches(existing, plan):
        _fill_listing(existing, plan)
        return existing
    if existing is None:
        return await _insert_plan_listing(session, slug, plan)

    fallback = price_listing_slug(plan)
    if fallback == slug:
        logger.warning(
            "[ThinkingCoin] Listing %s price=%s cannot sell plan %s at %s",
            slug,
            existing.price_minor,
            plan.key,
            plan.price_minor,
        )
        raise PlanUnavailableError
    return await _sell_on_slug(session, fallback, plan)


async def _pending_topup_orders(session: AsyncSession, user_id: int) -> list[MarketOrder]:
    """Pending thinking-coin checkouts for one buyer."""
    rows = await session.execute(
        select(MarketOrder)
        .join(MarketListing, MarketOrder.listing_id == MarketListing.id)
        .where(
            MarketOrder.user_id == user_id,
            MarketOrder.status == "pending",
            MarketListing.listing_kind == THINKING_COIN_TOPUP_KIND,
        )
    )
    return list(rows.scalars().all())


async def close_expired_pending_topups(
    session: AsyncSession,
    user_id: int,
    *,
    now: datetime | None = None,
) -> bool:
    """Mark this buyer's unpaid coin checkouts closed once the cashier window ends."""
    moment = now if now is not None else datetime.now(UTC)
    changed = False
    for order in await _pending_topup_orders(session, user_id):
        created = order.created_at
        if isinstance(created, datetime) and pending_topup_expired(created, now=moment):
            order.status = "closed"
            changed = True
    return changed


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
    now = datetime.now(UTC)
    reused = choose_reusable_topup(
        await _pending_topup_orders(session, user_id),
        listing_id=int(listing.id),
        price_minor=plan.price_minor,
        coins=plan.coins,
        now=now,
    )
    if reused is not None:
        await session.commit()
        await session.refresh(reused)
        return reused
    order = MarketOrder(
        user_id=user_id,
        listing_id=listing.id,
        out_trade_no=f"MG{user_id}{secrets.token_hex(12)}"[:64],
        status="pending",
        amount_minor=plan.price_minor,
        currency="CNY",
        granted_coins=plan.coins,
    )
    session.add(order)
    await session.commit()
    await session.refresh(order)
    return order


async def credit_paid_topup_order(session: AsyncSession, order: MarketOrder) -> int:
    """Credit persistent coins once for a paid top-up. Returns the credited amount."""
    existing = (
        await session.execute(
            select(ThinkingCoinLedger.id).where(
                ThinkingCoinLedger.user_id == order.user_id,
                ThinkingCoinLedger.reason == LEDGER_ALIPAY_PURCHASE,
                ThinkingCoinLedger.ref_type == LEDGER_REF_TYPE,
                ThinkingCoinLedger.ref_id == str(order.id),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return 0

    coins = _coins_for_paid_order(order)
    await credit_wallet(
        session,
        int(order.user_id),
        coins,
        LEDGER_ALIPAY_PURCHASE,
        ref_type=LEDGER_REF_TYPE,
        ref_id=str(order.id),
        daily=False,
    )
    logger.info(
        "[ThinkingCoin] Alipay top-up credited user_id=%s order_id=%s coins=%s",
        order.user_id,
        order.id,
        coins,
    )
    return coins
