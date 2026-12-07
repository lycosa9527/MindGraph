"""Alipay top-up of thinking coins at the test rate (1 yuan = 100 coins).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import secrets
from typing import Final

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import object_session

from models.domain.markets import MarketListing, MarketOrder
from models.domain.thinking_coin import ThinkingCoinLedger
from services.auth.thinking_coin.wallet_service import credit_wallet
from utils.auth.thinking_coin_config import LEDGER_ALIPAY_PURCHASE

logger = logging.getLogger(__name__)

THINKING_COIN_TOPUP_KIND: Final[str] = "thinking_coin_topup"
TOPUP_LISTING_SLUG: Final[str] = "thinking-coin-topup"
COINS_PER_YUAN: Final[int] = 100
TOPUP_YUAN_MIN: Final[int] = 1
TOPUP_YUAN_MAX: Final[int] = 100
TOPUP_RETURN_PATH: Final[str] = "/thinking-coins/upgrade"
LEDGER_REF_TYPE: Final[str] = "market_order"


def coins_for_yuan(yuan: int) -> int:
    """Coins credited for a whole-yuan test purchase."""
    if yuan < TOPUP_YUAN_MIN or yuan > TOPUP_YUAN_MAX:
        raise ValueError("yuan out of range")
    return yuan * COINS_PER_YUAN


def amount_minor_for_yuan(yuan: int) -> int:
    """Order amount in fen for a whole-yuan test purchase."""
    if yuan < TOPUP_YUAN_MIN or yuan > TOPUP_YUAN_MAX:
        raise ValueError("yuan out of range")
    return yuan * 100


def coins_for_amount_minor(amount_minor: int) -> int:
    """Coins for a stored order amount. One yuan (100 fen) credits 100 coins."""
    if amount_minor <= 0 or amount_minor % 100 != 0:
        raise ValueError("thinking coin topup amount must be a positive whole yuan")
    yuan = amount_minor // 100
    if yuan < TOPUP_YUAN_MIN or yuan > TOPUP_YUAN_MAX:
        raise ValueError("yuan out of range")
    return yuan * COINS_PER_YUAN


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


async def ensure_topup_listing(session: AsyncSession) -> MarketListing:
    """Return the single test SKU used for variable-yuan thinking-coin orders."""
    existing = await _listing_by_slug(session, TOPUP_LISTING_SLUG)
    if existing is not None:
        if not existing.is_active:
            existing.is_active = True
        return existing

    listing = MarketListing(
        slug=TOPUP_LISTING_SLUG,
        listing_kind=THINKING_COIN_TOPUP_KIND,
        title="思维币",
        description="测试价：1 元 = 100 思维币",
        price_minor=100,
        currency="CNY",
        extra_json={"coins_per_yuan": COINS_PER_YUAN},
        is_active=True,
    )
    try:
        async with session.begin_nested():
            session.add(listing)
            await session.flush()
    except IntegrityError:
        _discard_unpersisted_listing(listing)
        existing = await _listing_by_slug(session, TOPUP_LISTING_SLUG)
        if existing is None:
            raise
        return existing
    return listing


async def create_topup_order(session: AsyncSession, *, user_id: int, yuan: int) -> MarketOrder:
    """Insert a pending Alipay order. Coins are credited only after payment."""
    listing = await ensure_topup_listing(session)
    order = MarketOrder(
        user_id=user_id,
        listing_id=listing.id,
        out_trade_no=f"MG{user_id}{secrets.token_hex(12)}"[:64],
        status="pending",
        amount_minor=amount_minor_for_yuan(yuan),
        currency="CNY",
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

    coins = coins_for_amount_minor(int(order.amount_minor))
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
