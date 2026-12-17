"""
Async repository for market (市场) tables.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from datetime import UTC, datetime
from typing import Optional, Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from models.domain.markets import (
    MarketEntitlement,
    MarketListing,
    MarketOrder,
    MarketPayment,
    MarketSubscription,
)
from .base import BaseRepository

CATALOG_KINDS = ("template", "course", "subscription_plan")


class MarketListingRepository(BaseRepository[MarketListing]):
    """Sellable market listings; internal coin quotes and seeded demos are not SKUs."""

    model = MarketListing

    @staticmethod
    def _catalog():
        return select(MarketListing).where(
            MarketListing.is_active.is_(True),
            MarketListing.listing_kind.in_(CATALOG_KINDS),
            ~MarketListing.slug.startswith("demo-"),
            MarketListing.price_minor > 0,
            MarketListing.currency == "CNY",
        )

    async def get_sellable(self, listing_id: int) -> Optional[MarketListing]:
        """Use the same catalog rules at checkout and when browsing."""
        return (await self.session.execute(self._catalog().where(MarketListing.id == listing_id))).scalar_one_or_none()

    async def list_active(
        self,
        *,
        include_subscriptions: bool = False,
        listing_kind: Optional[str] = None,
        scene: Optional[str] = None,
        subject: Optional[str] = None,
        product_type: Optional[str] = None,
        after_id: Optional[int] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[MarketListing]:
        """Active market listings ordered by ``id ASC``.

        Prefer ``after_id`` (id of the last row returned) over ``offset`` for
        keyset pagination; ``offset`` remains for backwards compatibility.
        """
        stmt = self._catalog()
        if not include_subscriptions:
            stmt = stmt.where(MarketListing.listing_kind != "subscription_plan")
        if listing_kind:
            stmt = stmt.where(MarketListing.listing_kind == listing_kind)
        if scene and scene != "全部":
            stmt = stmt.where(MarketListing.scene == scene)
        if subject and subject != "全部":
            stmt = stmt.where(MarketListing.subject == subject)
        if product_type and product_type != "全部":
            stmt = stmt.where(MarketListing.product_type == product_type)
        if after_id is not None:
            stmt = stmt.where(MarketListing.id > after_id)
        stmt = stmt.order_by(MarketListing.id.asc()).limit(limit)
        if after_id is None and offset:
            stmt = stmt.offset(offset)
        result = await self.session.execute(stmt)
        return result.scalars().all()


class MarketOrderRepository(BaseRepository[MarketOrder]):
    """Buyer order history and settlement lookups."""

    model = MarketOrder

    async def lock_by_out_trade_no(self, out_trade_no: str) -> Optional[MarketOrder]:
        """Refresh stale ORM state after waiting for another settlement transaction."""
        result = await self.session.execute(
            select(MarketOrder)
            .where(MarketOrder.out_trade_no == out_trade_no)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def get_for_buyer(self, order_id: int, user_id: int) -> Optional[MarketOrder]:
        """Load the order and listing only for the specified buyer."""
        result = await self.session.execute(
            select(MarketOrder)
            .where(MarketOrder.id == order_id, MarketOrder.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: int,
        *,
        before_id: Optional[int] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[MarketOrder]:
        """User's orders ordered by ``id DESC`` (≈ newest first)."""
        conditions = [MarketOrder.user_id == user_id]
        if before_id is not None:
            conditions.append(MarketOrder.id < before_id)
        stmt = (
            select(MarketOrder)
            .options(
                selectinload(MarketOrder.listing),
                selectinload(MarketOrder.payment),
            )
            .where(*conditions)
            .order_by(MarketOrder.id.desc())
            .limit(limit)
        )
        if before_id is None and offset:
            stmt = stmt.offset(offset)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def admin_list(
        self,
        *,
        status: Optional[str] = None,
        before_id: Optional[int] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[MarketOrder]:
        """Admin order list ordered by ``id DESC``.

        Prefer ``before_id`` keyset cursor over ``offset`` to keep deep
        admin pages cheap on the orders table.
        """
        stmt = select(MarketOrder).options(
            selectinload(MarketOrder.listing),
            selectinload(MarketOrder.user),
            selectinload(MarketOrder.payment),
        )
        if status:
            stmt = stmt.where(MarketOrder.status == status)
        if before_id is not None:
            stmt = stmt.where(MarketOrder.id < before_id)
        stmt = stmt.order_by(MarketOrder.id.desc()).limit(limit)
        if before_id is None and offset:
            stmt = stmt.offset(offset)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def count_admin(self, *, status: Optional[str] = None) -> int:
        """Count orders for the admin summary."""
        stmt = select(func.count()).select_from(MarketOrder)
        if status:
            stmt = stmt.where(MarketOrder.status == status)
        result = await self.session.execute(stmt)
        return int(result.scalar_one() or 0)


class MarketPaymentRepository(BaseRepository[MarketPayment]):
    """Lookup of previously settled gateway transactions."""

    model = MarketPayment

    async def already_recorded(self, trade_no: str, notify_id: str | None) -> bool:
        """An unsettled order cannot use an already recorded trade or delivery."""
        match = MarketPayment.trade_no == trade_no
        if notify_id:
            match = or_(match, MarketPayment.notify_id == notify_id)
        return await self.exists(match)


class MarketEntitlementRepository(BaseRepository[MarketEntitlement]):
    """Access grants from settled orders."""

    model = MarketEntitlement

    async def list_active_for_user(self, user_id: int) -> Sequence[MarketEntitlement]:
        """List unexpired purchases."""
        now = datetime.now(UTC).replace(tzinfo=None)
        result = await self.session.execute(
            select(MarketEntitlement)
            .options(selectinload(MarketEntitlement.listing))
            .where(
                MarketEntitlement.user_id == user_id,
                or_(MarketEntitlement.expires_at.is_(None), MarketEntitlement.expires_at > now),
            )
            .order_by(MarketEntitlement.created_at.desc())
        )
        return result.scalars().all()


class MarketSubscriptionRepository(BaseRepository[MarketSubscription]):
    """Subscription intent and agreement lookups."""

    model = MarketSubscription

    async def get_open_for_user_listing(self, user_id: int, listing_id: int) -> Optional[MarketSubscription]:
        """Find the most recent unclosed intent."""
        result = await self.session.execute(
            select(MarketSubscription)
            .options(selectinload(MarketSubscription.listing))
            .where(
                MarketSubscription.user_id == user_id,
                MarketSubscription.listing_id == listing_id,
                MarketSubscription.status.in_(("pending", "active", "past_due")),
            )
            .order_by(MarketSubscription.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_by_agreement_id(self, agreement_no: str) -> Optional[MarketSubscription]:
        """Serialize charges and cancellation on the agreement."""
        result = await self.session.execute(
            select(MarketSubscription)
            .options(selectinload(MarketSubscription.listing))
            .where(MarketSubscription.alipay_agreement_id == agreement_no)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: int) -> Sequence[MarketSubscription]:
        """List buyer subscriptions newest first."""
        result = await self.session.execute(
            select(MarketSubscription)
            .options(selectinload(MarketSubscription.listing))
            .where(MarketSubscription.user_id == user_id)
            .order_by(MarketSubscription.created_at.desc())
        )
        return result.scalars().all()

    async def admin_list(
        self,
        *,
        before_id: Optional[int] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[MarketSubscription]:
        """Admin subscription list ordered by ``id DESC``."""
        stmt = (
            select(MarketSubscription)
            .options(selectinload(MarketSubscription.listing), selectinload(MarketSubscription.user))
            .order_by(MarketSubscription.id.desc())
            .limit(limit)
        )
        if before_id is not None:
            stmt = stmt.where(MarketSubscription.id < before_id)
        elif offset:
            stmt = stmt.offset(offset)
        result = await self.session.execute(stmt)
        return result.scalars().all()
