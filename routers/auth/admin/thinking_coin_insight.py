"""Platform thinking-coin dashboard and trial-user balances.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from models.domain.auth import Organization, User
from models.domain.markets import MarketListing, MarketOrder
from models.domain.thinking_coin import ThinkingCoinCoupon, ThinkingCoinLedger, ThinkingCoinWallet
from routers.auth.dependencies import get_async_db_with_request_rls, require_settings_thinking_coins
from services.auth.thinking_coin.alipay_topup import THINKING_COIN_TOPUP_KIND
from services.auth.thinking_coin.coupon_redeem import STATUS_REDEEMED, STATUS_UNUSED, STATUS_VOID
from utils.auth.admin_scope import AdminScope
from utils.auth.role_constants import ROLE_PERSONAL_TRIAL
from utils.auth.school_tier_defs import SCHOOL_TIER_TRIAL
from utils.auth.school_tier_effective import effective_school_tier_for_org
from utils.auth.thinking_coin_config import LEDGER_ALIPAY_PURCHASE
from utils.db.rls_context import RlsContext, apply_rls_context_async

router = APIRouter(prefix="/admin/thinking-coins", tags=["admin-thinking-coins"])

_BEIJING = timezone(timedelta(hours=8))
_PAGE_SIZE = 50
_PRODUCT_LIMIT = 12
_LEDGER_LIMIT = 100
_TITLE_LIMIT = 8


def paid_product_names(titles: list[str | None]) -> list[str]:
    """Unique paid listing titles, keeping the first (most recent) occurrence."""
    seen: list[str] = []
    for title in titles:
        name = (title or "").strip()
        if name and name not in seen:
            seen.append(name)
        if len(seen) >= _TITLE_LIMIT:
            break
    return seen


def _now_naive_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _effective_trial_org_clause():
    """Orgs currently on trial, including paid schools whose subscription expired."""
    now = _now_naive_utc()
    return or_(
        Organization.school_tier == SCHOOL_TIER_TRIAL,
        and_(Organization.expires_at.is_not(None), Organization.expires_at < now),
    )


def _trial_user_clause():
    """Personal trial accounts plus every member of an effective trial school."""
    return or_(
        User.role == ROLE_PERSONAL_TRIAL,
        and_(User.organization_id.is_not(None), _effective_trial_org_clause()),
    )


def _is_trial_user(user: User, org: Organization | None) -> bool:
    if user.role == ROLE_PERSONAL_TRIAL:
        return True
    if org is None or user.organization_id is None:
        return False
    return effective_school_tier_for_org(org) == SCHOOL_TIER_TRIAL


def _org_label(org: Organization | None) -> str | None:
    if org is None:
        return None
    display = (org.display_name or "").strip()
    if display:
        return display
    name = (org.name or "").strip()
    return name or None


def _beijing_bounds(now: datetime) -> tuple[datetime, datetime]:
    """Naive UTC instants for Beijing today and the first of this month."""
    local = now.astimezone(_BEIJING)
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    month = day.replace(day=1)
    return (
        day.astimezone(timezone.utc).replace(tzinfo=None),
        month.astimezone(timezone.utc).replace(tzinfo=None),
    )


def _like_patterns(q: str) -> list[str]:
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    patterns = [f"%{escaped}%"]
    if 2 <= len(escaped) <= 16:
        patterns.append("%" + "%".join(escaped) + "%")
    return patterns


def _fuzzy(column, q: str):
    return or_(*(column.ilike(pattern, escape="\\") for pattern in _like_patterns(q)))


def _coin_paid():
    return (MarketOrder.status == "paid") & (MarketListing.listing_kind == THINKING_COIN_TOPUP_KIND)


async def _as_system(db: AsyncSession) -> None:
    await apply_rls_context_async(db, RlsContext.system_bootstrap())


async def _int(db: AsyncSession, stmt) -> int:
    value = (await db.execute(stmt)).scalar_one()
    return int(value or 0)


async def _revenue(db: AsyncSession, day_start: datetime, month_start: datetime) -> dict[str, int]:
    paid = _coin_paid()
    pending = (MarketOrder.status == "pending") & (MarketListing.listing_kind == THINKING_COIN_TOPUP_KIND)
    base = select(func.count(MarketOrder.id)).join(MarketListing, MarketListing.id == MarketOrder.listing_id)
    amount = select(func.coalesce(func.sum(MarketOrder.amount_minor), 0)).join(
        MarketListing, MarketListing.id == MarketOrder.listing_id
    )
    payers = select(func.count(func.distinct(MarketOrder.user_id))).join(
        MarketListing, MarketListing.id == MarketOrder.listing_id
    )
    return {
        "paid_orders": await _int(db, base.where(paid)),
        "pending_orders": await _int(db, base.where(pending)),
        "paying_users": await _int(db, payers.where(paid)),
        "paid_amount_minor": await _int(db, amount.where(paid)),
        "paid_amount_today_minor": await _int(db, amount.where(paid, MarketOrder.paid_at >= day_start)),
        "paid_amount_month_minor": await _int(db, amount.where(paid, MarketOrder.paid_at >= month_start)),
        "pending_amount_minor": await _int(db, amount.where(pending)),
    }


async def _coin_stock(db: AsyncSession) -> dict[str, int]:
    wallets = select(
        func.count(ThinkingCoinWallet.user_id),
        func.coalesce(func.sum(ThinkingCoinWallet.balance), 0),
        func.coalesce(func.sum(ThinkingCoinWallet.daily_balance), 0),
    )
    count, balance, daily = (await db.execute(wallets)).one()
    purchased = select(func.coalesce(func.sum(ThinkingCoinLedger.delta), 0)).where(
        ThinkingCoinLedger.reason == LEDGER_ALIPAY_PURCHASE,
        ThinkingCoinLedger.delta > 0,
    )
    granted = select(func.coalesce(func.sum(ThinkingCoinLedger.delta), 0)).where(
        ThinkingCoinLedger.delta > 0,
        ThinkingCoinLedger.reason != LEDGER_ALIPAY_PURCHASE,
    )
    spent = select(func.coalesce(func.sum(-ThinkingCoinLedger.delta), 0)).where(ThinkingCoinLedger.delta < 0)
    return {
        "wallet_users": int(count or 0),
        "coins_outstanding": int(balance or 0),
        "coins_daily": int(daily or 0),
        "coins_lasting": int(balance or 0) - int(daily or 0),
        "coins_sold": await _int(db, purchased),
        "coins_granted": await _int(db, granted),
        "coins_spent": await _int(db, spent),
    }


async def _coupon_counts(db: AsyncSession) -> dict[str, int]:
    rows = (
        await db.execute(
            select(ThinkingCoinCoupon.status, func.count(ThinkingCoinCoupon.id)).group_by(ThinkingCoinCoupon.status)
        )
    ).all()
    counts = {str(name): int(total) for name, total in rows}
    return {
        "coupons_unused": counts.get(STATUS_UNUSED, 0),
        "coupons_redeemed": counts.get(STATUS_REDEEMED, 0),
        "coupons_void": counts.get(STATUS_VOID, 0),
    }


async def _products(db: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(
                MarketListing.title,
                func.count(MarketOrder.id),
                func.coalesce(func.sum(MarketOrder.amount_minor), 0),
            )
            .join(MarketListing, MarketListing.id == MarketOrder.listing_id)
            .where(_coin_paid())
            .group_by(MarketListing.title)
            .order_by(func.sum(MarketOrder.amount_minor).desc(), MarketListing.title.asc())
            .limit(_PRODUCT_LIMIT)
        )
    ).all()
    return [
        {"title": (title or "").strip() or "—", "orders": int(orders), "amount_minor": int(amount or 0)}
        for title, orders, amount in rows
    ]


@router.get("/dashboard")
async def thinking_coin_dashboard(
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
) -> dict[str, Any]:
    """Paid orders, coin stock, trial users, and coupon counts."""
    await _as_system(db)
    day_start, month_start = _beijing_bounds(datetime.now(timezone.utc))
    trial_users = await _int(
        db,
        select(func.count(User.id))
        .select_from(User)
        .outerjoin(Organization, Organization.id == User.organization_id)
        .where(_trial_user_clause()),
    )
    payload: dict[str, Any] = {"trial_users": trial_users}
    payload.update(await _revenue(db, day_start, month_start))
    payload.update(await _coin_stock(db))
    payload.update(await _coupon_counts(db))
    payload["products"] = await _products(db)
    return payload


def _user_label(user: User) -> str | None:
    name = (user.name or "").strip()
    if name:
        return name
    phone = (user.phone or "").strip()
    return phone or ((user.email or "").strip() or None)


async def _paid_by_user(db: AsyncSession, user_ids: list[int]) -> dict[int, tuple[int, list[str]]]:
    if not user_ids:
        return {}
    rows = (
        await db.execute(
            select(MarketOrder.user_id, MarketListing.title)
            .join(MarketListing, MarketListing.id == MarketOrder.listing_id)
            .where(_coin_paid(), MarketOrder.user_id.in_(user_ids))
            .order_by(MarketOrder.paid_at.desc().nulls_last(), MarketOrder.id.desc())
        )
    ).all()
    grouped: dict[int, list[str | None]] = {user_id: [] for user_id in user_ids}
    for user_id, title in rows:
        grouped.setdefault(int(user_id), []).append(title)
    return {user_id: (len(titles), paid_product_names(titles)) for user_id, titles in grouped.items()}


@router.get("/trial-users")
async def list_trial_users(
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
    q: str = Query("", max_length=64),
    page: int = Query(1, ge=1, le=200),
) -> dict[str, Any]:
    """All trial users: personal trial plus members of effective trial schools."""
    await _as_system(db)
    filters = [_trial_user_clause()]
    keyword = q.strip()
    if keyword:
        filters.append(
            or_(
                _fuzzy(User.name, keyword),
                _fuzzy(User.phone, keyword),
                _fuzzy(Organization.name, keyword),
                _fuzzy(Organization.display_name, keyword),
            )
        )
    total = await _int(
        db,
        select(func.count(User.id))
        .select_from(User)
        .outerjoin(Organization, Organization.id == User.organization_id)
        .where(*filters),
    )
    result = await db.execute(
        select(User, ThinkingCoinWallet, Organization)
        .outerjoin(ThinkingCoinWallet, ThinkingCoinWallet.user_id == User.id)
        .outerjoin(Organization, Organization.id == User.organization_id)
        .where(*filters)
        .order_by(ThinkingCoinWallet.balance.desc().nulls_last(), User.id.asc())
        .offset((page - 1) * _PAGE_SIZE)
        .limit(_PAGE_SIZE)
    )
    pairs = result.all()
    paid = await _paid_by_user(db, [int(user.id) for user, _wallet, _org in pairs])
    users: list[dict[str, Any]] = []
    for user, wallet, org in pairs:
        balance = int(wallet.balance) if wallet is not None else 0
        daily = int(wallet.daily_balance) if wallet is not None else 0
        count, products = paid.get(int(user.id), (0, []))
        users.append(
            {
                "user_id": int(user.id),
                "name": _user_label(user),
                "phone": user.phone,
                "organization_name": _org_label(org),
                "balance": balance,
                "daily_balance": daily,
                "lasting_balance": balance - daily,
                "recharged": count > 0,
                "recharge_count": count,
                "paid_products": products,
            }
        )
    return {"total": total, "page": page, "page_size": _PAGE_SIZE, "users": users}


@router.get("/trial-users/{user_id}/ledger")
async def trial_user_ledger(
    user_id: int,
    _scope: AdminScope = Depends(require_settings_thinking_coins),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
) -> dict[str, Any]:
    """Recent ledger rows for one trial account."""
    await _as_system(db)
    user = await db.get(User, user_id)
    org = None
    if user is not None and user.organization_id is not None:
        org = await db.get(Organization, int(user.organization_id))
    if user is None or not _is_trial_user(user, org):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    rows = (
        await db.execute(
            select(ThinkingCoinLedger)
            .where(ThinkingCoinLedger.user_id == user_id)
            .order_by(ThinkingCoinLedger.created_at.desc(), ThinkingCoinLedger.id.desc())
            .limit(_LEDGER_LIMIT)
        )
    ).scalars()
    entries = [
        {
            "id": int(row.id),
            "delta": int(row.delta),
            "balance_after": int(row.balance_after),
            "reason": row.reason,
            "created_at": row.created_at.isoformat() if row.created_at is not None else None,
        }
        for row in rows
    ]
    return {"user_id": user_id, "name": _user_label(user), "entries": entries}
