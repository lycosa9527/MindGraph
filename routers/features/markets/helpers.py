"""
Market router helpers.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import os

from fastapi import HTTPException, status
from pydantic import BaseModel

from config.settings import config
from models.domain.markets import MarketOrder
from services.auth.thinking_coin.alipay_topup import is_thinking_coin_topup_listing


def markets_payments_enabled() -> bool:
    """Catalog/checkout APIs serve Markets and thinking-coin Alipay packs."""
    return bool(config.FEATURE_MARKETS or config.FEATURE_THINKING_COINS)


def require_markets_enabled() -> None:
    """Only the Markets flag opens the catalog and subscriptions."""
    if not config.FEATURE_MARKETS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


def subscription_signups_enabled() -> bool:
    """Agreement signing needs a separate collector to initiate scheduled deductions."""
    return config.FEATURE_MARKETS and os.getenv("ALIPAY_RECURRING_COLLECTION_ENABLED", "").strip().lower() == "true"


def require_subscription_signups() -> None:
    """Keep existing agreements manageable even when new sales are suspended."""
    if not subscription_signups_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


def require_checkout_enabled(order: MarketOrder) -> None:
    """Match checkout to its own feature, even if the other checkout is active."""
    if is_thinking_coin_topup_listing(order.listing):
        if not config.FEATURE_THINKING_COINS:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    else:
        require_markets_enabled()


class OrderOut(BaseModel):
    """Buyer-visible payment record shared by checkout and personal history."""

    id: int
    listing_id: int
    listing_slug: str | None
    listing_title: str | None
    listing_kind: str | None
    out_trade_no: str
    status: str
    amount_minor: int
    currency: str
    subscription_id: int | None
    payment_method: str | None
    created_at: str
    paid_at: str | None
    alipay_state: str | None = None


def order_out(order: MarketOrder, alipay_state: str | None = None) -> OrderOut:
    """Use persisted order amounts, never the current catalog price."""
    listing = order.listing
    via_alipay = order.alipay_trade_no or order.payment is not None or order.status == "pending"
    return OrderOut(
        id=order.id,
        listing_id=order.listing_id,
        listing_slug=listing.slug if listing else None,
        listing_title=listing.title if listing else None,
        listing_kind=listing.listing_kind if listing else None,
        out_trade_no=order.out_trade_no,
        status=order.status,
        amount_minor=order.amount_minor,
        currency=order.currency,
        subscription_id=order.subscription_id,
        payment_method="alipay" if via_alipay else None,
        created_at=order.created_at.isoformat(),
        paid_at=order.paid_at.isoformat() if order.paid_at else None,
        alipay_state=alipay_state,
    )
