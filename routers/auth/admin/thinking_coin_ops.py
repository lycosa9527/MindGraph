"""Admin lists for thinking-coin wallets, pack orders, and coupons.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import String, and_, case, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from models.domain.auth import Organization, User
from models.domain.markets import MarketListing, MarketOrder
from models.domain.thinking_coin import ThinkingCoinCoupon, ThinkingCoinLedger, ThinkingCoinWallet
from routers.auth.dependencies import get_async_db_with_request_rls, require_settings_thinking_coins
from services.auth.thinking_coin.coupon_redeem import (
    STATUS_REDEEMED,
    STATUS_UNUSED,
    STATUS_VOID,
    CouponRedeemError,
    generate_coupon_code,
    validate_coupon_code_shape,
)
from services.auth.thinking_coin.alipay_topup import (
    LEDGER_REF_TYPE,
    coins_for_amount_minor,
    is_thinking_coin_topup_listing,
)
from services.auth.thinking_coin.wallet_service import safe_commit
from utils.auth.thinking_coin_config import LEDGER_ALIPAY_PURCHASE
from utils.auth.admin_scope import AdminScope
from utils.db.rls_context import RlsContext, apply_rls_context_async

router = APIRouter(prefix="/admin/thinking-coins", tags=["admin-thinking-coins"])

_ORDER_STATUSES = frozenset({"pending", "paid", "closed", "cancelled"})
_ORDER_TYPES = frozenset({"topup", "subscription", "other"})
_PLAN_KEYS = frozenset({"trial", "pack", "pro", "annual"})
_COUPON_LIST_SCOPES = frozenset({"issued", "redeemed", "all"})
_BEIJING = timezone(timedelta(hours=8))
_PAGE_SIZE = 50
_SOLO_BATCH_PREFIX = "solo-"


class CouponIssueBody(BaseModel):
    """Create one or more unused redeem codes."""

    coins: int = Field(ge=1, le=100_000)
    quantity: int = Field(default=1, ge=1, le=100)
    code: Optional[str] = None
    note: Optional[str] = Field(default=None, max_length=200)
    expires_at: Optional[datetime] = None


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _user_label(user: User | None) -> str | None:
    if user is None:
        return None
    name = (user.name or "").strip()
    if name:
        return name
    phone = (user.phone or "").strip()
    if phone:
        return phone
    email = (user.email or "").strip()
    return email or None


def _actor_user_id(scope: AdminScope) -> int | None:
    raw_id = getattr(scope.actor, "id", None)
    if raw_id is None:
        return None
    return int(raw_id)


def _batch_key_expr():
    """Real batch_id, or solo-{id} for legacy single rows without a batch."""
    return func.coalesce(
        ThinkingCoinCoupon.batch_id,
        func.concat(_SOLO_BATCH_PREFIX, cast(ThinkingCoinCoupon.id, String)),
    )


def _coupon_batch_clause(batch_id: str):
    key = (batch_id or "").strip()
    if not key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
    if key.startswith(_SOLO_BATCH_PREFIX):
        try:
            coupon_id = int(key[len(_SOLO_BATCH_PREFIX) :])
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found") from exc
        return and_(ThinkingCoinCoupon.id == coupon_id, ThinkingCoinCoupon.batch_id.is_(None))
    return ThinkingCoinCoupon.batch_id == key


async def _as_system(db: AsyncSession) -> None:
    """Panel sessions cannot read every wallet or listing. Rebind for this query."""
    await apply_rls_context_async(db, RlsContext.system_bootstrap())


@router.get("/wallets")
async def list_wallets(
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
    limit: int = Query(100, ge=1, le=200),
) -> dict[str, list[dict[str, object]]]:
    """Wallets with the largest persistent-inclusive balance first."""
    await _as_system(db)
    result = await db.execute(
        select(ThinkingCoinWallet, User)
        .join(User, User.id == ThinkingCoinWallet.user_id)
        .order_by(ThinkingCoinWallet.balance.desc(), ThinkingCoinWallet.user_id.asc())
        .limit(limit)
    )
    rows: list[dict[str, object]] = []
    for wallet, user in result.all():
        balance = int(wallet.balance)
        daily = int(wallet.daily_balance)
        rows.append(
            {
                "user_id": int(wallet.user_id),
                "name": _user_label(user),
                "phone": user.phone,
                "balance": balance,
                "daily_balance": daily,
                "lasting_balance": balance - daily,
            }
        )
    return {"wallets": rows}


def _beijing_day_start(day: date) -> datetime:
    """Naive UTC instant for Beijing midnight, matching stored order timestamps."""
    local = datetime(day.year, day.month, day.day, tzinfo=_BEIJING)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def _order_coins(listing: MarketListing | None, amount_minor: int) -> int | None:
    extra = listing.extra_json if listing is not None else None
    if isinstance(extra, dict):
        coins = extra.get("coins")
        if isinstance(coins, int) and coins > 0:
            return coins
    if is_thinking_coin_topup_listing(listing):
        try:
            return coins_for_amount_minor(amount_minor)
        except ValueError:
            return None
    return None


def _order_type(order: MarketOrder) -> str:
    listing = order.listing
    if is_thinking_coin_topup_listing(listing):
        return "topup"
    kind = listing.listing_kind if listing is not None else ""
    if order.subscription_id is not None or kind == "subscription_plan":
        return "subscription"
    return "other"


def _like_patterns(q: str) -> list[str]:
    """Substring match, plus an ordered-character pattern so 王萱 hits 王雅萱."""
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    patterns = [f"%{escaped}%"]
    if 2 <= len(escaped) <= 16:
        patterns.append("%" + "%".join(escaped) + "%")
    return patterns


def _fuzzy(column, q: str):
    return or_(*(column.ilike(pattern, escape="\\") for pattern in _like_patterns(q)))


def _search_clause(q: str):
    parts = [
        _fuzzy(User.name, q),
        _fuzzy(User.phone, q),
        _fuzzy(Organization.name, q),
        _fuzzy(Organization.display_name, q),
        _fuzzy(MarketOrder.out_trade_no, q),
        _fuzzy(MarketOrder.alipay_trade_no, q),
    ]
    if q.isdigit():
        parts.append(MarketOrder.user_id == int(q))
        parts.append(MarketOrder.id == int(q))
    return or_(*parts)


def _plan_clause(plan: str):
    slugs = {
        "trial": ("thinking-coin-trial",),
        "pack": ("thinking-coin-topup",),
        "pro": ("thinking-coin-pro", "thinking-coin-sub"),
        "annual": ("thinking-coin-annual",),
    }[plan]
    parts = [
        MarketListing.slug.in_(slugs),
        MarketListing.extra_json["plan"].astext == plan,
    ]
    if plan == "pack":
        parts.append(
            (MarketListing.listing_kind == "thinking_coin_topup") & MarketListing.extra_json["plan"].astext.is_(None)
        )
    return or_(*parts)


def _type_clause(order_type: str):
    topup = MarketListing.listing_kind == "thinking_coin_topup"
    subscription = or_(
        MarketOrder.subscription_id.is_not(None),
        MarketListing.listing_kind == "subscription_plan",
    )
    if order_type == "topup":
        return topup
    if order_type == "subscription":
        return subscription
    return ~topup & ~subscription


def _credited_exists():
    return (
        select(ThinkingCoinLedger.id)
        .where(
            ThinkingCoinLedger.user_id == MarketOrder.user_id,
            ThinkingCoinLedger.reason == LEDGER_ALIPAY_PURCHASE,
            ThinkingCoinLedger.ref_type == LEDGER_REF_TYPE,
            ThinkingCoinLedger.ref_id == cast(MarketOrder.id, String),
        )
        .exists()
    )


@router.get("/orders")
async def list_orders(
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
    status_filter: Optional[str] = Query(None, alias="status"),
    q: Optional[str] = Query(None, max_length=80),
    org: Optional[str] = Query(None, max_length=80),
    plan: Optional[str] = Query(None),
    order_type: Optional[str] = Query(None),
    payment: Optional[str] = Query(None),
    credited: Optional[str] = Query(None),
    created_from: Optional[date] = Query(None),
    created_to: Optional[date] = Query(None),
    page: int = Query(1, ge=1, le=200),
) -> dict[str, object]:
    """Order list for later ops: identity, payment, credit, and filters."""
    await _as_system(db)
    if status_filter is not None and status_filter not in _ORDER_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown order status")
    if plan is not None and plan not in _PLAN_KEYS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown plan")
    if order_type is not None and order_type not in _ORDER_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown order type")
    if payment is not None and payment not in {"alipay", "none"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown payment")
    if credited is not None and credited not in {"yes", "no"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown credit filter")

    shared: list[ColumnElement[bool]] = []
    needle = (q or "").strip()
    org_needle = (org or "").strip()
    if needle:
        shared.append(_search_clause(needle))
    if org_needle:
        shared.append(or_(_fuzzy(Organization.name, org_needle), _fuzzy(Organization.display_name, org_needle)))
    if created_from is not None:
        shared.append(MarketOrder.created_at >= _beijing_day_start(created_from))
    if created_to is not None:
        shared.append(MarketOrder.created_at < _beijing_day_start(created_to + timedelta(days=1)))
    if plan is not None:
        shared.append(_plan_clause(plan))
    if order_type is not None:
        shared.append(_type_clause(order_type))
    if payment == "alipay":
        shared.append(or_(MarketOrder.alipay_trade_no.is_not(None), MarketOrder.status == "pending"))
    elif payment == "none":
        shared.append(MarketOrder.alipay_trade_no.is_(None))
        shared.append(MarketOrder.status != "pending")
    if credited == "yes":
        shared.append(_credited_exists())
    elif credited == "no":
        shared.append(~_credited_exists())

    joined = (
        select(MarketOrder.status, func.count())
        .join(User, User.id == MarketOrder.user_id)
        .outerjoin(Organization, Organization.id == User.organization_id)
        .outerjoin(MarketListing, MarketListing.id == MarketOrder.listing_id)
        .where(*shared)
        .group_by(MarketOrder.status)
    )
    count_rows = (await db.execute(joined)).all()
    status_counts = {name: 0 for name in _ORDER_STATUSES}
    for name, count in count_rows:
        if name in status_counts:
            status_counts[name] = int(count)

    page_filters: list[ColumnElement[bool]] = list(shared)
    if status_filter is not None:
        page_filters.append(MarketOrder.status == status_filter)
    total = int(
        (
            await db.execute(
                select(func.count())
                .select_from(MarketOrder)
                .join(User, User.id == MarketOrder.user_id)
                .outerjoin(Organization, Organization.id == User.organization_id)
                .outerjoin(MarketListing, MarketListing.id == MarketOrder.listing_id)
                .where(*page_filters)
            )
        ).scalar_one()
    )
    result = await db.execute(
        select(MarketOrder)
        .options(
            selectinload(MarketOrder.listing),
            selectinload(MarketOrder.user).selectinload(User.organization),
            selectinload(MarketOrder.payment),
        )
        .join(User, User.id == MarketOrder.user_id)
        .outerjoin(Organization, Organization.id == User.organization_id)
        .outerjoin(MarketListing, MarketListing.id == MarketOrder.listing_id)
        .where(*page_filters)
        .order_by(MarketOrder.id.desc())
        .offset((page - 1) * _PAGE_SIZE)
        .limit(_PAGE_SIZE)
    )
    orders = list(result.scalars().all())
    order_ids = [str(order.id) for order in orders]
    credited_ids: set[str] = set()
    if order_ids:
        credited_result = await db.execute(
            select(ThinkingCoinLedger.ref_id).where(
                ThinkingCoinLedger.reason == LEDGER_ALIPAY_PURCHASE,
                ThinkingCoinLedger.ref_type == LEDGER_REF_TYPE,
                ThinkingCoinLedger.ref_id.in_(order_ids),
            )
        )
        credited_ids = {str(ref_id) for ref_id in credited_result.scalars().all() if ref_id}

    rows: list[dict[str, object]] = []
    for order in orders:
        listing = order.listing
        user = order.user
        organization = user.organization if user is not None else None
        org_name = None
        if organization is not None:
            org_name = (organization.display_name or "").strip() or (organization.name or "").strip() or None
        trade_no = order.alipay_trade_no or (order.payment.trade_no if order.payment is not None else None)
        rows.append(
            {
                "id": int(order.id),
                "user_id": int(order.user_id),
                "user_name": _user_label(user),
                "phone": user.phone if user is not None else None,
                "organization_name": org_name,
                "listing_id": int(order.listing_id),
                "listing_title": listing.title if listing is not None else None,
                "listing_slug": listing.slug if listing is not None else None,
                "order_type": _order_type(order),
                "coins": _order_coins(listing, int(order.amount_minor)),
                "credited": str(order.id) in credited_ids,
                "amount_minor": int(order.amount_minor),
                "currency": order.currency,
                "status": order.status,
                "payment_method": "alipay" if trade_no or order.status == "pending" else None,
                "out_trade_no": order.out_trade_no,
                "alipay_trade_no": trade_no,
                "created_at": _iso(order.created_at),
                "paid_at": _iso(order.paid_at),
            }
        )
    return {
        "total": total,
        "page": page,
        "page_size": _PAGE_SIZE,
        "status_counts": status_counts,
        "plans": [
            {"key": "trial", "label_key": "thinkingCoins.plan.trialName"},
            {"key": "pack", "label_key": "thinkingCoins.plan.packName"},
            {"key": "pro", "label_key": "thinkingCoins.tier.sub"},
            {"key": "annual", "label_key": "thinkingCoins.tier.annual"},
        ],
        "orders": rows,
    }


def _coupon_scope_clause(scope: str):
    if scope == "issued":
        return ThinkingCoinCoupon.status.in_((STATUS_UNUSED, STATUS_VOID))
    if scope == "redeemed":
        return ThinkingCoinCoupon.status == STATUS_REDEEMED
    return None


async def _coupon_status_counts(db: AsyncSession) -> dict[str, int]:
    rows = (
        await db.execute(
            select(ThinkingCoinCoupon.status, func.count(ThinkingCoinCoupon.id)).group_by(ThinkingCoinCoupon.status)
        )
    ).all()
    counts = {str(name): int(total) for name, total in rows}
    return {
        "unused": counts.get(STATUS_UNUSED, 0),
        "redeemed": counts.get(STATUS_REDEEMED, 0),
        "void": counts.get(STATUS_VOID, 0),
    }


@router.get("/coupons/summary")
async def coupon_summary(
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
) -> dict[str, object]:
    """Simple coupon counters for the admin dashboard segment."""
    await _as_system(db)
    day_start = _beijing_day_start(datetime.now(_BEIJING).date()).replace(tzinfo=timezone.utc)
    counts = await _coupon_status_counts(db)
    coins_unused = (
        await db.execute(
            select(func.coalesce(func.sum(ThinkingCoinCoupon.coins), 0)).where(
                ThinkingCoinCoupon.status == STATUS_UNUSED
            )
        )
    ).scalar_one()
    coins_redeemed = (
        await db.execute(
            select(func.coalesce(func.sum(ThinkingCoinCoupon.coins), 0)).where(
                ThinkingCoinCoupon.status == STATUS_REDEEMED
            )
        )
    ).scalar_one()
    redeemed_today = (
        await db.execute(
            select(func.count(ThinkingCoinCoupon.id)).where(
                ThinkingCoinCoupon.status == STATUS_REDEEMED,
                ThinkingCoinCoupon.redeemed_at >= day_start,
            )
        )
    ).scalar_one()
    return {
        **counts,
        "issued": counts["unused"] + counts["void"],
        "coins_unused": int(coins_unused or 0),
        "coins_redeemed": int(coins_redeemed or 0),
        "redeemed_today": int(redeemed_today or 0),
    }


def _escape_like(keyword: str) -> str:
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/coupons")
async def list_coupons(
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
    scope: str = Query("all"),
    q: str = Query("", max_length=64),
    page: int = Query(1, ge=1, le=200),
) -> dict[str, object]:
    """Redeem codes by scope: issued (unused/void), redeemed, or all."""
    await _as_system(db)
    list_scope = scope if scope in _COUPON_LIST_SCOPES else "all"
    filters = []
    scope_clause = _coupon_scope_clause(list_scope)
    if scope_clause is not None:
        filters.append(scope_clause)
    keyword = q.strip()
    if keyword:
        pattern = f"%{_escape_like(keyword)}%"
        filters.append(
            or_(
                ThinkingCoinCoupon.code.ilike(pattern, escape="\\"),
                ThinkingCoinCoupon.note.ilike(pattern, escape="\\"),
            )
        )
    where = and_(*filters) if filters else None
    count_stmt = select(func.count(ThinkingCoinCoupon.id))
    list_stmt = select(ThinkingCoinCoupon)
    if where is not None:
        count_stmt = count_stmt.where(where)
        list_stmt = list_stmt.where(where)
    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    result = await db.execute(
        list_stmt.order_by(ThinkingCoinCoupon.id.desc()).offset((page - 1) * _PAGE_SIZE).limit(_PAGE_SIZE)
    )
    coupons = list(result.scalars().all())
    user_ids = {int(row.redeemed_by_user_id) for row in coupons if row.redeemed_by_user_id is not None}
    names: dict[int, str | None] = {}
    phones: dict[int, str | None] = {}
    if user_ids:
        users = await db.execute(select(User).where(User.id.in_(user_ids)))
        for user in users.scalars().all():
            names[int(user.id)] = _user_label(user)
            phones[int(user.id)] = user.phone
    rows = [
        {
            "id": int(row.id),
            "code": row.code,
            "coins": int(row.coins),
            "status": row.status,
            "note": row.note,
            "batch_id": row.batch_id or f"{_SOLO_BATCH_PREFIX}{int(row.id)}",
            "redeemed_by_user_id": row.redeemed_by_user_id,
            "redeemed_by_name": names.get(int(row.redeemed_by_user_id))
            if row.redeemed_by_user_id is not None
            else None,
            "redeemed_by_phone": phones.get(int(row.redeemed_by_user_id))
            if row.redeemed_by_user_id is not None
            else None,
            "redeemed_at": _iso(row.redeemed_at),
            "expires_at": _iso(row.expires_at),
            "created_at": _iso(row.created_at),
        }
        for row in coupons
    ]
    return {
        "total": total,
        "page": page,
        "page_size": _PAGE_SIZE,
        "scope": list_scope,
        "status_counts": await _coupon_status_counts(db),
        "coupons": rows,
    }


@router.get("/coupons/batches")
async def list_coupon_batches(
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
    q: str = Query("", max_length=64),
    page: int = Query(1, ge=1, le=200),
) -> dict[str, object]:
    """Issued coupons grouped by batch for customer handoff."""
    await _as_system(db)
    batch_key = _batch_key_expr().label("batch_id")
    filters: list[ColumnElement[bool]] = [ThinkingCoinCoupon.status.in_((STATUS_UNUSED, STATUS_VOID, STATUS_REDEEMED))]
    keyword = q.strip()
    if keyword:
        pattern = f"%{_escape_like(keyword)}%"
        filters.append(
            or_(
                ThinkingCoinCoupon.code.ilike(pattern, escape="\\"),
                ThinkingCoinCoupon.note.ilike(pattern, escape="\\"),
            )
        )
    where = and_(*filters)
    grouped = (
        select(
            batch_key,
            func.max(ThinkingCoinCoupon.note).label("note"),
            func.max(ThinkingCoinCoupon.coins).label("coins"),
            func.count(ThinkingCoinCoupon.id).label("quantity"),
            func.sum(case((ThinkingCoinCoupon.status == STATUS_UNUSED, 1), else_=0)).label("unused"),
            func.sum(case((ThinkingCoinCoupon.status == STATUS_REDEEMED, 1), else_=0)).label("redeemed"),
            func.sum(case((ThinkingCoinCoupon.status == STATUS_VOID, 1), else_=0)).label("voided"),
            func.min(ThinkingCoinCoupon.created_at).label("created_at"),
            func.max(ThinkingCoinCoupon.expires_at).label("expires_at"),
            func.max(ThinkingCoinCoupon.created_by_user_id).label("created_by_user_id"),
        )
        .where(where)
        .group_by(batch_key)
        .subquery()
    )
    total = int((await db.execute(select(func.count()).select_from(grouped))).scalar_one() or 0)
    result = await db.execute(
        select(grouped)
        .order_by(grouped.c.created_at.desc().nullslast(), grouped.c.batch_id.desc())
        .offset((page - 1) * _PAGE_SIZE)
        .limit(_PAGE_SIZE)
    )
    batch_rows = list(result.all())
    creator_ids = {int(row.created_by_user_id) for row in batch_rows if row.created_by_user_id is not None}
    creator_names: dict[int, str | None] = {}
    if creator_ids:
        users = await db.execute(select(User).where(User.id.in_(creator_ids)))
        for user in users.scalars().all():
            creator_names[int(user.id)] = _user_label(user)
    rows = [
        {
            "batch_id": str(row.batch_id),
            "note": row.note,
            "coins": int(row.coins or 0),
            "quantity": int(row.quantity or 0),
            "unused": int(row.unused or 0),
            "redeemed": int(row.redeemed or 0),
            "voided": int(row.voided or 0),
            "created_by_user_id": int(row.created_by_user_id) if row.created_by_user_id is not None else None,
            "created_by_name": creator_names.get(int(row.created_by_user_id))
            if row.created_by_user_id is not None
            else None,
            "created_at": _iso(row.created_at),
            "expires_at": _iso(row.expires_at),
        }
        for row in batch_rows
    ]
    return {
        "total": total,
        "page": page,
        "page_size": _PAGE_SIZE,
        "status_counts": await _coupon_status_counts(db),
        "batches": rows,
    }


@router.get("/coupons/batches/{batch_id}/codes")
async def list_coupon_batch_codes(
    batch_id: str,
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
) -> dict[str, object]:
    """Codes in one batch, for copy-to-customer flows."""
    await _as_system(db)
    clause = _coupon_batch_clause(batch_id)
    result = await db.execute(select(ThinkingCoinCoupon).where(clause).order_by(ThinkingCoinCoupon.id.asc()))
    coupons = list(result.scalars().all())
    if not coupons:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
    first = coupons[0]
    return {
        "batch_id": batch_id,
        "note": first.note,
        "coins": int(first.coins),
        "expires_at": _iso(first.expires_at),
        "quantity": len(coupons),
        "codes": [row.code for row in coupons],
        "unused_codes": [row.code for row in coupons if row.status == STATUS_UNUSED],
    }


@router.post("/coupons/batches/{batch_id}/void")
async def void_coupon_batch(
    batch_id: str,
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
) -> dict[str, object]:
    """Void every unused code in a batch. Redeemed codes stay redeemed."""
    await _as_system(db)
    clause = _coupon_batch_clause(batch_id)
    result = await db.execute(select(ThinkingCoinCoupon).where(clause))
    coupons = list(result.scalars().all())
    if not coupons:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
    voided = 0
    for coupon in coupons:
        if coupon.status == STATUS_UNUSED:
            coupon.status = STATUS_VOID
            voided += 1
    if voided == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No unused coupons to void in this batch",
        )
    await safe_commit(db)
    return {"ok": True, "voided": voided}


def _parse_coupon_expiry(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@router.post("/coupons", status_code=status.HTTP_201_CREATED)
async def issue_coupon(
    body: CouponIssueBody,
    scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
) -> dict[str, object]:
    """Issue one or more unused codes in a single batch."""
    await _as_system(db)
    quantity = int(body.quantity)
    note = (body.note or "").strip() or None
    expires_at = _parse_coupon_expiry(body.expires_at)
    creator_id = _actor_user_id(scope)
    batch_id = uuid.uuid4().hex
    codes: list[str] = []
    if quantity == 1 and (body.code or "").strip():
        try:
            codes = [validate_coupon_code_shape((body.code or "").strip())]
        except CouponRedeemError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid coupon code") from exc
    else:
        codes = [generate_coupon_code() for _ in range(quantity)]
    for code in codes:
        db.add(
            ThinkingCoinCoupon(
                code=code,
                coins=int(body.coins),
                status=STATUS_UNUSED,
                note=note,
                expires_at=expires_at,
                batch_id=batch_id,
                created_by_user_id=creator_id,
            )
        )
    try:
        await safe_commit(db)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Coupon code already exists") from exc
    return {
        "batch_id": batch_id,
        "code": codes[0],
        "codes": codes,
        "count": len(codes),
        "coins": int(body.coins),
        "note": note,
    }


@router.post("/coupons/{coupon_id}/void")
async def void_coupon(
    coupon_id: int,
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
) -> dict[str, bool]:
    """Void an unused code. Redeemed codes stay redeemed."""
    await _as_system(db)
    coupon = (
        await db.execute(select(ThinkingCoinCoupon).where(ThinkingCoinCoupon.id == coupon_id))
    ).scalar_one_or_none()
    if coupon is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Coupon not found")
    if coupon.status != STATUS_UNUSED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only unused coupons can be voided")
    coupon.status = STATUS_VOID
    await safe_commit(db)
    return {"ok": True}
