"""
B2C subscription lifecycle helpers.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import secrets
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.markets import MarketListing, MarketSubscription
from repositories.markets_repo import MarketSubscriptionRepository
from services.markets.alipay_agreement_sign import listing_sign_metadata
from services.markets.checkout import lock_checkout_buyer


def build_external_agreement_no(user_id: int) -> str:
    """Allocate a merchant reference once for the lifetime of an intent."""
    token = secrets.token_hex(8)
    return f"MGSub{user_id}{token}"[:64]


async def get_or_create_subscription_intent(
    session: AsyncSession,
    *,
    user: User,
    listing: MarketListing,
) -> MarketSubscription:
    """Serialize intent creation even when there is no subscription row to lock."""
    await lock_checkout_buyer(session, user.id)
    repo = MarketSubscriptionRepository(session)
    existing = await repo.get_open_for_user_listing(user.id, listing.id)
    if existing is not None and not existing.external_agreement_no:
        # A concurrent sign may have assigned a reference to this legacy row.
        await session.refresh(existing, with_for_update=True)
    if existing is not None and existing.status != "cancelled":
        if not existing.external_agreement_no and not existing.alipay_agreement_id:
            existing.external_agreement_no = build_external_agreement_no(user.id)
        return existing

    sub = MarketSubscription(
        user_id=user.id,
        listing_id=listing.id,
        status="pending",
        external_agreement_no=build_external_agreement_no(user.id),
    )
    session.add(sub)
    await session.flush()
    return sub


def subscription_to_dict(sub: MarketSubscription) -> dict[str, Any]:
    """Expose agreed prices even after a listing changes."""
    listing = sub.listing
    billing = listing_sign_metadata(listing) if listing else None
    if billing and sub.agreed_price_minor is not None:
        billing["price_minor"] = sub.agreed_price_minor
        billing["interval"] = sub.agreed_interval or billing["interval"]
    return {
        "id": sub.id,
        "listing_id": sub.listing_id,
        "listing_slug": listing.slug if listing else None,
        "listing_title": listing.title if listing else None,
        "status": sub.status,
        "external_agreement_no": sub.external_agreement_no,
        "alipay_agreement_id": sub.alipay_agreement_id,
        "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
        "started_at": sub.started_at.isoformat() if sub.started_at else None,
        "cancelled_at": sub.cancelled_at.isoformat() if sub.cancelled_at else None,
        "created_at": sub.created_at.isoformat() if sub.created_at else None,
        "billing": billing,
    }
