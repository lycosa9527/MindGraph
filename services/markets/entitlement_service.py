"""
Grant and query user entitlements for Markets B2C access.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional, Sequence

from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from models.domain.markets import MarketEntitlement, MarketListing
from repositories.markets_repo import MarketEntitlementRepository


def entitlement_expires_from_listing(listing: MarketListing, *, paid_at: datetime) -> Optional[datetime]:
    """Compute expiry for one-time SKUs with ``access_days`` in ``extra_json``."""
    extra = listing.extra_json or {}
    access_days = extra.get("access_days")
    if access_days is None:
        return None
    if isinstance(access_days, str) and access_days.isascii() and access_days.isdecimal():
        access_days = int(access_days)
    if isinstance(access_days, bool) or not isinstance(access_days, int) or access_days <= 0:
        raise ValueError("access_days must be a positive number of days")
    try:
        return paid_at + timedelta(days=access_days)
    except OverflowError as exc:
        raise ValueError("access_days exceeds the supported date range") from exc


async def grant_or_extend_entitlement(
    session: AsyncSession,
    *,
    user_id: int,
    listing_id: int,
    expires_at: Optional[datetime],
    order_id: Optional[int] = None,
    subscription_id: Optional[int] = None,
) -> MarketEntitlement:
    """Atomically retain the longest grant and the payment that provided it."""
    if subscription_id is not None and expires_at is None:
        raise ValueError("A paid subscription requires a finite period end")

    grant = insert(MarketEntitlement).values(
        user_id=user_id,
        listing_id=listing_id,
        order_id=order_id,
        subscription_id=subscription_id,
        expires_at=expires_at,
    )
    # NULL is perpetual access. A delayed shorter grant must not replace its source either.
    current = MarketEntitlement.expires_at
    incoming = grant.excluded.expires_at
    extends = current.is_not(None) & (incoming.is_(None) | (incoming > current))
    statement = grant.on_conflict_do_update(
        index_elements=[MarketEntitlement.user_id, MarketEntitlement.listing_id],
        set_={
            "expires_at": case((extends, incoming), else_=current),
            "order_id": case((extends, grant.excluded.order_id), else_=MarketEntitlement.order_id),
            "subscription_id": case((extends, grant.excluded.subscription_id), else_=MarketEntitlement.subscription_id),
        },
    ).returning(MarketEntitlement)
    result = await session.execute(statement.options(lazyload("*")), execution_options={"populate_existing": True})
    return result.scalar_one()


async def list_active_entitlements(session: AsyncSession, user_id: int) -> Sequence[MarketEntitlement]:
    """List active entitlements."""
    repo = MarketEntitlementRepository(session)
    return await repo.list_active_for_user(user_id)


def entitlement_to_dict(row: MarketEntitlement, listing: Optional[MarketListing]) -> dict[str, Any]:
    """Entitlement to dict."""
    return {
        "listing_id": row.listing_id,
        "listing_slug": listing.slug if listing else None,
        "listing_title": listing.title if listing else None,
        "listing_kind": listing.listing_kind if listing else None,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "subscription_id": row.subscription_id,
        "order_id": row.order_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
