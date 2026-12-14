"""Shared checkout invariants for Alipay PC page payments."""

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.markets import MarketListing, MarketOrder
from services.markets.alipay_common import utc_now_naive

CASHIER_WINDOW = timedelta(minutes=15)
_FIRST_QUERY_DELAY = timedelta(minutes=2)


def cashier_deadline(created_at: datetime) -> datetime:
    """Return an absolute UTC deadline, including for naive UTC database timestamps."""
    opened = created_at.replace(tzinfo=UTC) if created_at.tzinfo is None else created_at.astimezone(UTC)
    return opened + CASHIER_WINDOW


async def lock_checkout_buyer(session: AsyncSession, user_id: int) -> None:
    """Serialize create-or-reuse even when the first pending order doesn't exist yet."""
    result = await session.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))
    result.scalar_one()


async def open_checkout(
    session: AsyncSession,
    *,
    user_id: int,
    listing: MarketListing,
    granted_coins: int | None = None,
    access_days: int | None = None,
) -> tuple[MarketOrder, bool]:
    """Open one cashier per buyer and exact quote. Return the row and whether it was created."""
    if (granted_coins is None) == (access_days is None):
        raise ValueError("Checkout requires exactly one coin or access quote")
    if (granted_coins is not None and granted_coins <= 0) or (access_days is not None and access_days < 0):
        raise ValueError("Invalid checkout grant")
    if listing.currency != "CNY" or listing.price_minor <= 0:
        raise ValueError("Checkout requires a positive CNY price")
    await lock_checkout_buyer(session, user_id)
    now = utc_now_naive()
    cutoff = now - CASHIER_WINDOW
    same_quote = and_(
        MarketOrder.listing_id == listing.id,
        MarketOrder.amount_minor == listing.price_minor,
        MarketOrder.currency == listing.currency,
        MarketOrder.granted_coins == granted_coins,
        MarketOrder.access_days == access_days,
    )
    candidates = await session.scalars(
        select(MarketOrder)
        .where(
            MarketOrder.user_id == user_id,
            MarketOrder.status == "pending",
            MarketOrder.subscription_id.is_(None),
            or_(MarketOrder.created_at <= cutoff, same_quote),
        )
        .order_by(MarketOrder.created_at.desc(), MarketOrder.id.desc())
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    chosen = None
    for candidate in candidates:
        if chosen is None and candidate.created_at > cutoff:
            chosen = candidate
        else:
            candidate.status = "closed"
    created = chosen is None
    if chosen is None:
        chosen = MarketOrder(
            user_id=user_id,
            listing_id=listing.id,
            out_trade_no=f"MG{user_id}{secrets.token_hex(12)}",
            status="pending",
            amount_minor=listing.price_minor,
            currency=listing.currency,
            granted_coins=granted_coins,
            access_days=access_days,
            created_at=now,
            next_query_at=now + _FIRST_QUERY_DELAY,
        )
        session.add(chosen)
    await session.commit()
    await session.refresh(chosen)
    return chosen, created


async def close_expired_orders(session: AsyncSession, user_id: int) -> None:
    """Never overwrite a concurrent payment. A local expiry still needs reconciliation."""
    cutoff = utc_now_naive() - CASHIER_WINDOW
    result = await session.execute(
        update(MarketOrder)
        .where(
            MarketOrder.user_id == user_id,
            MarketOrder.status == "pending",
            MarketOrder.subscription_id.is_(None),
            MarketOrder.created_at <= cutoff,
        )
        .values(status="closed")
        .returning(MarketOrder.id)
    )
    if result.first() is not None:
        await session.commit()
