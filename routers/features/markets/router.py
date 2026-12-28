"""
Public market (市场) API: listings, orders, Alipay notify.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import logging
import os
from datetime import UTC, datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.domain.markets import MarketSubscription
from repositories.markets_repo import MarketListingRepository, MarketOrderRepository, MarketSubscriptionRepository
from routers.api.helpers import check_endpoint_rate_limit, normalize_external_base_url
from routers.auth.dependencies import get_current_user
from routers.features.markets.helpers import (
    OrderOut,
    markets_payments_enabled,
    order_out,
    require_checkout_enabled,
    require_markets_enabled,
    require_subscription_signups,
    subscription_signups_enabled,
)
from services.auth.thinking_coin.alipay_topup import THINKING_COIN_TOPUP_KIND
from services.markets.alipay_agreement_sign import build_agreement_sign_form_html
from services.markets.alipay_agreement_unsign import unsign_agreement
from services.markets.alipay_common import (
    UPGRADE_RETURN_PATH,
    listing_billing_interval,
    markets_return_url,
    minor_to_yuan_str,
    trade_notify_url,
    utc_now_naive,
)
from services.markets.alipay_notify_dispatch import dispatch_alipay_notify
from services.markets.alipay_page_pay import build_page_pay_form_html
from services.markets.alipay_settings import AlipayEnvConfig, load_alipay_config
from services.markets.alipay_trade_query import alipay_trade_state, query_trade_by_out_trade_no
from services.markets.checkout import cashier_deadline, close_expired_orders, open_checkout
from services.markets.entitlement_service import (
    entitlement_expires_from_listing,
    entitlement_to_dict,
    list_active_entitlements,
)
from services.markets.notify_process import fulfill_pending_order_from_query
from services.markets.subscription_service import (
    build_external_agreement_no,
    get_or_create_subscription_intent,
    subscription_to_dict,
)
from services.monitoring.module_activity import schedule_module_activity
from services.utils.error_types import DATABASE_ERRORS
from utils.db.rls_request import bind_system_bootstrap_rls_dependency
from utils.db.session_open import release_open_transaction

logger = logging.getLogger(__name__)

router = APIRouter()


async def _require_alipay_config() -> AlipayEnvConfig:
    """Read and validate certificate material outside the event loop."""
    cfg = await asyncio.to_thread(load_alipay_config)
    if cfg is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Alipay is not configured",
        )
    return cfg


def _user_external_logon_id(user: User) -> str:
    """User external logon id."""
    if user.email:
        return str(user.email)
    if user.phone:
        return str(user.phone)
    return f"mg_user_{user.id}"


def _markets_return_url(
    cfg: AlipayEnvConfig,
    *,
    order_id: int | None = None,
    return_path: str = UPGRADE_RETURN_PATH,
    extra_query: Optional[dict[str, str]] = None,
) -> str | None:
    """Browser return after Alipay page pay or agreement sign."""
    external = normalize_external_base_url(os.getenv("EXTERNAL_BASE_URL", ""))
    return markets_return_url(
        external or cfg.notify_base_url,
        order_id=order_id,
        return_path=return_path,
        extra_query=extra_query,
    )


class ListingOut(BaseModel):
    """ListingOut helper."""

    id: int
    slug: str
    listing_kind: str
    title: str
    description: Optional[str]
    price_minor: int
    currency: str
    product_type: Optional[str]
    scene: Optional[str]
    subject: Optional[str]
    extra_json: Optional[dict[str, Any]]


class OrderCreateBody(BaseModel):
    """OrderCreateBody helper."""

    listing_id: int = Field(ge=1)


class SubscriptionIntentBody(BaseModel):
    """SubscriptionIntentBody helper."""

    listing_id: int = Field(ge=1)


class SubscriptionOut(BaseModel):
    """SubscriptionOut helper."""

    id: int
    listing_id: int
    listing_slug: Optional[str]
    listing_title: Optional[str]
    status: str
    external_agreement_no: Optional[str]
    alipay_agreement_id: Optional[str]
    current_period_end: Optional[str]
    started_at: Optional[str]
    cancelled_at: Optional[str]
    created_at: str
    billing: Optional[dict[str, Any]] = None


class EntitlementOut(BaseModel):
    """EntitlementOut helper."""

    listing_id: int
    listing_slug: Optional[str]
    listing_title: Optional[str]
    listing_kind: Optional[str]
    expires_at: Optional[str]
    subscription_id: Optional[int]
    order_id: Optional[int]
    created_at: Optional[str]


@router.get("/listings", response_model=list[ListingOut])
async def list_listings(
    response: Response,
    listing_kind: Optional[str] = None,
    scene: Optional[str] = None,
    subject: Optional[str] = None,
    product_type: Optional[str] = None,
    after_id: Optional[int] = Query(
        None,
        ge=1,
        description="Keyset cursor: id of the last row from the previous page.",
    ),
    offset: int = Query(0, ge=0, description="Legacy offset; ignored when after_id is supplied."),
    limit: int = Query(50, ge=1, le=100),
    _system_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> list[ListingOut]:
    """List listings."""
    require_markets_enabled()
    repo = MarketListingRepository(db)
    rows = await repo.list_active(
        include_subscriptions=subscription_signups_enabled(),
        listing_kind=listing_kind,
        scene=scene,
        subject=subject,
        product_type=product_type,
        after_id=after_id,
        offset=offset,
        limit=limit,
    )
    if rows and len(rows) == limit:
        response.headers["X-Next-Cursor"] = str(rows[-1].id)
    return [
        ListingOut(
            id=r.id,
            slug=r.slug,
            listing_kind=r.listing_kind,
            title=r.title,
            description=r.description,
            price_minor=r.price_minor,
            currency=r.currency,
            product_type=r.product_type,
            scene=r.scene,
            subject=r.subject,
            extra_json=r.extra_json,
        )
        for r in rows
    ]


@router.post("/orders", response_model=OrderOut)
async def create_order(
    body: OrderCreateBody,
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    user: User = Depends(get_current_user),
) -> OrderOut:
    """Create order."""
    require_markets_enabled()
    await check_endpoint_rate_limit("market_order_create", f"user:{user.id}", max_requests=60, window_seconds=3600)
    listing = await MarketListingRepository(db).get_sellable(body.listing_id)
    if listing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
    if listing.listing_kind == "subscription_plan":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use subscription endpoint for subscription_plan listings",
        )

    now = utc_now_naive()
    try:
        expires = entitlement_expires_from_listing(listing, paid_at=now)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invalid access period") from exc
    access_days = (expires - now).days if expires else 0
    await _require_alipay_config()
    order, created = await open_checkout(db, user_id=user.id, listing=listing, access_days=access_days)
    if not created:
        return order_out(order)
    schedule_module_activity(
        user=user,
        module="markets",
        redis_activity_type="markets",
        details={"listing_id": listing.id, "order_id": order.id},
        detail=f"order listing={listing.id}",
        usage_source="mindgraph",
        usage_action="market_order",
        title=listing.title,
        prompt_preview=f"order listing={listing.id} amount={order.amount_minor}",
    )
    return order_out(order)


@router.post("/orders/{order_id}/pay", response_class=HTMLResponse)
async def pay_order(
    order_id: int,
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    user: User = Depends(get_current_user),
) -> HTMLResponse:
    """Return auto-submit HTML form to Alipay (PC page pay)."""
    order = await MarketOrderRepository(db).get_for_buyer(order_id, user.id)
    if order is None or order.listing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    require_checkout_enabled(order)
    if order.status != "pending" or order.currency != "CNY" or order.amount_minor <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order is not payable")
    expires_at = cashier_deadline(order.created_at)
    if expires_at <= datetime.now(UTC):
        await close_expired_orders(db, user.id)
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Checkout expired")
    await check_endpoint_rate_limit("market_page_pay", f"user:{user.id}", max_requests=20)
    cfg = await _require_alipay_config()
    listing = order.listing
    return_path = "/mindgraph"
    extra_query: dict[str, str] | None = None
    subject = listing.title
    if listing.listing_kind == THINKING_COIN_TOPUP_KIND:
        return_path = UPGRADE_RETURN_PATH
        extra_query = {"tab": "personal"}
        if not order.granted_coins or order.granted_coins < 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Missing checkout quote")
        subject = f"思维币 {order.granted_coins}"
    elif (
        listing.listing_kind not in ("template", "course") or listing.slug.startswith("demo-") or not listing.is_active
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Listing unavailable")

    try:
        html = await asyncio.to_thread(
            build_page_pay_form_html,
            cfg=cfg,
            expires_at=expires_at,
            out_trade_no=order.out_trade_no,
            total_amount_yuan=minor_to_yuan_str(order.amount_minor),
            subject=subject,
            notify_url=trade_notify_url(cfg),
            return_url=_markets_return_url(cfg, order_id=order.id, return_path=return_path, extra_query=extra_query),
        )
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Alipay checkout unavailable") from exc
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@router.get("/orders/{order_id}", response_model=OrderOut)
async def get_order(
    order_id: int,
    response: Response,
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    user: User = Depends(get_current_user),
) -> OrderOut:
    """Return the buyer's order; pending rows may reconcile via trade.query."""
    response.headers["Cache-Control"] = "no-store"
    orepo = MarketOrderRepository(db)
    buyer_id = user.id
    order = await orepo.get_for_buyer(order_id, buyer_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    require_checkout_enabled(order)
    body: dict[str, Any] | None = None
    if order.status == "pending":
        await release_open_transaction(db)
        await check_endpoint_rate_limit("market_trade_query", f"user:{buyer_id}", max_requests=60)
        cfg = await _require_alipay_config()
        body = await asyncio.to_thread(query_trade_by_out_trade_no, cfg, order.out_trade_no)
        try:
            order = await fulfill_pending_order_from_query(db, order_id, order.out_trade_no, cfg, body)
        except DATABASE_ERRORS:
            logger.exception("[Markets] Trade query fulfill failed order_id=%s", order_id)
            await db.rollback()
            order = await orepo.get_for_buyer(order_id, buyer_id)
            if order is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found") from None
    state = alipay_trade_state(body)
    if order.status in ("paid", "closed"):
        state = order.status
    elif state in ("paid", "closed"):
        state = "pending"
    return order_out(order, alipay_state=state)


@router.get("/orders", response_model=list[OrderOut])
async def my_orders(
    response: Response,
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    user: User = Depends(get_current_user),
    before_id: Optional[int] = Query(
        None,
        ge=1,
        description="Keyset cursor: id of the last row from the previous page.",
    ),
    offset: int = Query(0, ge=0, description="Legacy offset; ignored when before_id is supplied."),
    limit: int = Query(50, ge=1, le=100),
) -> list[OrderOut]:
    """My orders."""
    if not markets_payments_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    response.headers["Cache-Control"] = "no-store"
    await close_expired_orders(db, user.id)
    repo = MarketOrderRepository(db)
    rows = await repo.list_for_user(
        user.id,
        before_id=before_id,
        offset=offset,
        limit=limit,
    )
    if rows and len(rows) == limit:
        response.headers["X-Next-Cursor"] = str(rows[-1].id)
    return [order_out(r) for r in rows]


@router.get("/entitlements", response_model=list[EntitlementOut])
async def my_entitlements(
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    user: User = Depends(get_current_user),
) -> list[EntitlementOut]:
    """My entitlements."""
    require_markets_enabled()
    rows = await list_active_entitlements(db, user.id)
    return [EntitlementOut(**entitlement_to_dict(row, row.listing)) for row in rows]


@router.get("/subscriptions", response_model=list[SubscriptionOut])
async def my_subscriptions(
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    user: User = Depends(get_current_user),
) -> list[SubscriptionOut]:
    """My subscriptions."""
    require_markets_enabled()
    repo = MarketSubscriptionRepository(db)
    rows = await repo.list_for_user(user.id)
    return [SubscriptionOut(**subscription_to_dict(row)) for row in rows]


@router.post("/subscriptions/intent", response_model=SubscriptionOut)
async def subscription_intent(
    body: SubscriptionIntentBody,
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    user: User = Depends(get_current_user),
) -> SubscriptionOut:
    """Create or reuse a pending subscription for a recurring plan."""
    require_subscription_signups()
    listing = await MarketListingRepository(db).get_sellable(body.listing_id)
    if listing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found")
    if listing.listing_kind != "subscription_plan":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Listing is not a subscription_plan",
        )
    sub = await get_or_create_subscription_intent(db, user=user, listing=listing)
    await db.commit()
    await db.refresh(sub)
    schedule_module_activity(
        user=user,
        module="markets",
        redis_activity_type="markets",
        details={"listing_id": listing.id, "subscription_id": sub.id},
        detail=f"subscription listing={listing.id}",
        usage_source="mindgraph",
        usage_action="market_order",
        title=f"subscription:{sub.id}",
        prompt_preview=f"subscription_intent listing={listing.id}",
    )
    return SubscriptionOut(**subscription_to_dict(sub))


@router.post("/subscriptions/{subscription_id}/sign", response_class=HTMLResponse)
async def sign_subscription(
    subscription_id: int,
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    user: User = Depends(get_current_user),
) -> HTMLResponse:
    """Return auto-submit HTML form for Alipay periodic agreement signing."""
    require_subscription_signups()
    await check_endpoint_rate_limit("market_agreement_sign", f"user:{user.id}", max_requests=10)
    cfg = await _require_alipay_config()
    sub = await db.get(MarketSubscription, subscription_id, with_for_update=True, populate_existing=True)
    if sub is None or sub.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    if sub.status not in ("pending", "past_due") or sub.alipay_agreement_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Subscription is not signable")

    listing = await MarketListingRepository(db).get_sellable(sub.listing_id)
    if listing is None or listing.listing_kind != "subscription_plan":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing missing")

    if not sub.external_agreement_no:
        sub.external_agreement_no = build_external_agreement_no(user.id)
    interval = listing_billing_interval(listing.extra_json)
    if sub.agreed_price_minor not in (None, listing.price_minor) or sub.agreed_interval not in (None, interval):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Subscription terms changed")
    sub.agreed_price_minor = listing.price_minor
    sub.agreed_interval = interval
    try:
        html = await asyncio.to_thread(
            build_agreement_sign_form_html,
            cfg=cfg,
            subscription=sub,
            listing=listing,
            external_logon_id=_user_external_logon_id(user),
            notify_url=trade_notify_url(cfg),
            return_url=_markets_return_url(cfg),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invalid subscription terms") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Alipay agreement unavailable") from exc
    await db.commit()
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@router.post("/subscriptions/{subscription_id}/cancel", response_model=SubscriptionOut)
async def cancel_subscription(
    subscription_id: int,
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    user: User = Depends(get_current_user),
) -> SubscriptionOut:
    """Cancel a subscription and unsign the Alipay agreement when present."""
    require_markets_enabled()
    sub = await db.get(MarketSubscription, subscription_id, with_for_update=True, populate_existing=True)
    if sub is None or sub.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    if sub.status == "cancelled":
        return SubscriptionOut(**subscription_to_dict(sub))

    if sub.alipay_agreement_id:
        agreement_no = sub.alipay_agreement_id
        cfg = await _require_alipay_config()
        try:
            await release_open_transaction(db)
            await asyncio.to_thread(unsign_agreement, cfg=cfg, agreement_no=agreement_no)
            await db.refresh(sub, with_for_update=True)
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Alipay could not confirm cancellation",
            ) from exc
        if sub.user_id != user.id or sub.alipay_agreement_id != agreement_no:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Subscription agreement changed")
        if sub.status == "cancelled":
            return SubscriptionOut(**subscription_to_dict(sub))

    sub.status = "cancelled"
    sub.cancelled_at = sub.cancelled_at or utc_now_naive()
    await db.commit()
    await db.refresh(sub)
    return SubscriptionOut(**subscription_to_dict(sub))


@router.post("/payments/alipay/notify", response_class=PlainTextResponse)
async def alipay_notify(
    request: Request,
    _system_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> PlainTextResponse:
    """Alipay async notification (unsigned route; signature verified inside)."""
    if not markets_payments_enabled():
        return PlainTextResponse("fail")
    cfg = await asyncio.to_thread(load_alipay_config)
    if cfg is None:
        logger.error("[Markets] Notify received but Alipay not configured")
        return PlainTextResponse("fail", status_code=503)

    try:
        form = await request.form()
        if len(form) != len(form.multi_items()) or not all(isinstance(value, str) for value in form.values()):
            return PlainTextResponse("fail")
        params: dict[str, Any] = dict(form)
        result = await dispatch_alipay_notify(db, params, cfg)
    except DATABASE_ERRORS:
        logger.exception("[Markets] Notify processing failed")
        await db.rollback()
        return PlainTextResponse("fail")
    return PlainTextResponse(result)
