"""User-facing thinking coin wallet API."""

from __future__ import annotations

import logging
from typing import Any, NoReturn, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.domain.markets import MarketListing, MarketOrder
from repositories.markets_repo import MarketOrderRepository
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from routers.auth.dependencies import get_current_user_optional
from routers.features.markets.helpers import require_markets_enabled
from services.auth.thinking_coin.alipay_topup import coins_from_listing, create_topup_order
from services.auth.thinking_coin.plan_catalog import PlanUnavailableError, load_published_plans
from services.auth.thinking_coin.checkin_service import ensure_wallet_bootstrap
from services.auth.thinking_coin.coupon_redeem import (
    CouponRedeemError,
    preview_coupon,
    redeem_coupon,
)
from services.auth.thinking_coin.eligibility import user_eligible_for_thinking_coins
from services.auth.thinking_coin.event_hub import mutation_to_footer, track_checkin, track_client_event
from services.auth.thinking_coin.ledger_enrichment import collect_earn_task_ids, load_earn_tasks_by_ids
from services.auth.thinking_coin.ledger_queries import fetch_ledger_page
from services.auth.thinking_coin.school_consult_notify import (
    map_notify_result_to_http_status,
    send_school_consult_notification,
)
from services.auth.thinking_coin.school_consult_validation import (
    NAME_MAX_LEN,
    NOTE_MAX_LEN,
    ORG_MAX_LEN,
    PHONE_MAX_LEN,
    TOPICS_MAX,
    note_required_for_topics,
    organization_required_for_topics,
    sanitize_consult_field,
    validate_consult_phone,
    validate_consult_topics,
)
from services.auth.thinking_coin.wallet_payload import build_wallet_payload
from services.auth.thinking_coin.wallet_service import get_balance
from services.markets.alipay_settings import load_alipay_config
from services.redis.cache.redis_org_cache import org_cache
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.auth import get_current_user
from utils.auth.thinking_coin_config import feature_thinking_coins_enabled
from utils.db.rls_context import RlsContext, apply_rls_context_async
from utils.db.rls_request import bind_system_bootstrap_rls_dependency

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/thinking-coins", tags=["thinking-coins"])


class LedgerItem(BaseModel):
    """One ledger row in API responses."""

    id: int
    delta: int
    balance_after: int
    reason: str
    ref_type: Optional[str] = None
    ref_id: Optional[str] = None
    task_title: Optional[str] = None
    task_title_en: Optional[str] = None
    created_at: str


class LedgerResponse(BaseModel):
    """Paginated ledger payload."""

    items: list[LedgerItem]
    total: int
    page: int
    limit: int


async def _load_org(user: User):
    org_id = getattr(user, "organization_id", None)
    if not org_id:
        return None
    try:
        return await org_cache.get_by_id(int(org_id))
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("[ThinkingCoins] org cache failed: %s", exc)
        return None


@router.get("/wallet")
async def get_wallet(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> dict[str, Any]:
    """Balance and active earn tasks."""
    if not feature_thinking_coins_enabled():
        return {"balance": 0, "daily_balance": 0, "eligible": False, "earn_tasks": []}

    org = await _load_org(current_user)
    if user_eligible_for_thinking_coins(current_user, org):
        await ensure_wallet_bootstrap(db, current_user, org)
    return await build_wallet_payload(db, current_user, org)


@router.get("/ledger", response_model=LedgerResponse)
async def get_ledger(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> LedgerResponse:
    """Paginated thinking coin transaction history."""
    org = await _load_org(current_user)
    if not user_eligible_for_thinking_coins(current_user, org):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not eligible")

    rows, total = await fetch_ledger_page(db, int(current_user.id), page=page, limit=limit)
    earn_tasks_by_id = await load_earn_tasks_by_ids(db, collect_earn_task_ids(rows))
    items = []
    for row in rows:
        task_title: str | None = None
        task_title_en: str | None = None
        if row.ref_type == "earn_task" and row.ref_id:
            try:
                earn_task = earn_tasks_by_id.get(int(str(row.ref_id).strip()))
            except ValueError:
                earn_task = None
            if earn_task is not None:
                task_title = earn_task.title
                task_title_en = earn_task.title_en
        items.append(
            LedgerItem(
                id=row.id,
                delta=int(row.delta),
                balance_after=int(row.balance_after),
                reason=str(row.reason),
                ref_type=row.ref_type,
                ref_id=row.ref_id,
                task_title=task_title,
                task_title_en=task_title_en,
                created_at=row.created_at.isoformat() if row.created_at else "",
            )
        )
    return LedgerResponse(items=items, total=total, page=page, limit=limit)


class CheckInResponse(BaseModel):
    """Daily check-in result."""

    credited: int = Field(description="Coins credited this call (0 if already checked in)")
    balance: int
    thinking_coins: Optional[dict[str, Any]] = None


class ClaimEventBody(BaseModel):
    """Client-side product exploration event."""

    event_key: str = Field(min_length=1, max_length=64)


class ClaimEventResponse(BaseModel):
    """Client event claim result."""

    credited: int
    balance: int
    slug: Optional[str] = None
    thinking_coins: Optional[dict[str, Any]] = None


@router.post("/check-in", response_model=CheckInResponse)
async def post_check_in(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> CheckInResponse:
    """Explicit daily check-in (also runs on login via /wallet bootstrap)."""
    org = await _load_org(current_user)
    if not user_eligible_for_thinking_coins(current_user, org):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not eligible")

    mutation = await track_checkin(db, current_user, org)
    footer = mutation_to_footer(mutation)
    return CheckInResponse(
        credited=mutation.credited,
        balance=mutation.balance,
        thinking_coins=footer if mutation.eligible else None,
    )


@router.post("/claim-event", response_model=ClaimEventResponse)
async def post_claim_event(
    body: ClaimEventBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> ClaimEventResponse:
    """Credit once-per-day reward after a client-side exploration action."""
    if not feature_thinking_coins_enabled():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enabled")

    org = await _load_org(current_user)
    if not user_eligible_for_thinking_coins(current_user, org):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not eligible")

    mutation = await track_client_event(db, current_user, org, body.event_key)
    footer = mutation_to_footer(mutation)
    return ClaimEventResponse(
        credited=mutation.credited,
        balance=mutation.balance,
        slug=mutation.task_slug,
        thinking_coins=footer if mutation.eligible else None,
    )


class SchoolConsultationBody(BaseModel):
    """Consultation form submission (landing contact + school tab)."""

    name: str = Field(min_length=1, max_length=NAME_MAX_LEN)
    phone: str = Field(min_length=1, max_length=PHONE_MAX_LEN)
    organization: str = Field(default="", max_length=ORG_MAX_LEN)
    note: str = Field(default="", max_length=NOTE_MAX_LEN)
    topics: list[str] = Field(min_length=1, max_length=TOPICS_MAX)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Sanitize display name before outbound WeCom markdown."""
        return sanitize_consult_field(value, max_len=NAME_MAX_LEN)

    @field_validator("organization")
    @classmethod
    def validate_organization(cls, value: str) -> str:
        """Optional org — empty allowed until model_validator checks topic rules."""
        trimmed = value.strip()
        if not trimmed:
            return ""
        return sanitize_consult_field(trimmed, max_len=ORG_MAX_LEN)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        """Reject malformed contact numbers."""
        return validate_consult_phone(value)

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str) -> str:
        """Optional note — allow short multiline, still sanitized."""
        trimmed = value.strip()
        if not trimmed:
            return ""
        return sanitize_consult_field(trimmed, max_len=NOTE_MAX_LEN, keep_newlines=True)

    @field_validator("topics")
    @classmethod
    def validate_topics(cls, value: list[str]) -> list[str]:
        """Require known topic ids."""
        return validate_consult_topics(value)

    @model_validator(mode="after")
    def validate_topic_dependent_fields(self) -> SchoolConsultationBody:
        """Enforce topic-dependent required fields after field validators."""
        if organization_required_for_topics(self.topics) and not self.organization:
            raise ValueError("organization required for selected topics")
        if note_required_for_topics(self.topics) and not self.note:
            raise ValueError("note required when topic includes other")
        return self


class SchoolConsultationResponse(BaseModel):
    """Acknowledgement for a delivered consultation request."""

    ok: bool = True


class AlipayTopupBody(BaseModel):
    """Which published plan to buy. Defaults to the coin pack."""

    plan_key: str = Field(default="pack", min_length=1, max_length=32)


class AlipayTopupResponse(BaseModel):
    """Pending order paid through Alipay PC website checkout."""

    order_id: int
    amount_minor: int
    coins: int


class PublishedPlanOut(BaseModel):
    """One plan on the upgrade page."""

    key: str
    name: str
    note: str
    price_yuan: float
    coins: int
    listed: bool
    purchasable: bool


class PublishedPlansResponse(BaseModel):
    """Plans last published from the admin console."""

    plans: list[PublishedPlanOut]


class CouponRedeemBody(BaseModel):
    """One-time coupon code submission."""

    code: str = Field(min_length=4, max_length=64)


class CouponRedeemResponse(BaseModel):
    """Coins credited from a redeemed coupon."""

    coins: int
    balance: int


class CouponPreviewResponse(BaseModel):
    """Gift-card details for a redeemable code (not yet spent)."""

    code: str
    coins: int
    note: Optional[str] = None
    expires_at: Optional[str] = None


class PersonalOrderOut(BaseModel):
    """One personal payment record for the thinking-coins upgrade page."""

    id: int
    listing_id: int
    listing_slug: Optional[str] = None
    listing_title: Optional[str] = None
    listing_kind: Optional[str] = None
    out_trade_no: str
    status: str
    amount_minor: int
    currency: str
    subscription_id: Optional[int] = None
    payment_method: Optional[str] = None
    created_at: str
    paid_at: Optional[str] = None


def _personal_order_out(order: MarketOrder) -> PersonalOrderOut:
    """Map a market order row for the personal orders modal."""
    listing = order.listing
    payment_method: str | None = None
    if order.alipay_trade_no or order.payment is not None or order.status == "pending":
        payment_method = "alipay"
    return PersonalOrderOut(
        id=order.id,
        listing_id=order.listing_id,
        listing_slug=listing.slug if listing is not None else None,
        listing_title=listing.title if listing is not None else None,
        listing_kind=listing.listing_kind if listing is not None else None,
        out_trade_no=order.out_trade_no,
        status=order.status,
        amount_minor=order.amount_minor,
        currency=order.currency,
        subscription_id=order.subscription_id,
        payment_method=payment_method,
        created_at=order.created_at.isoformat() if order.created_at else "",
        paid_at=order.paid_at.isoformat() if order.paid_at else None,
    )


_COUPON_ERROR_STATUS: dict[str, tuple[int, str]] = {
    "invalid": (status.HTTP_400_BAD_REQUEST, "Invalid coupon code"),
    "used": (status.HTTP_409_CONFLICT, "Coupon already used"),
    "expired": (status.HTTP_410_GONE, "Coupon expired"),
    "void": (status.HTTP_410_GONE, "Coupon is void"),
}


@router.post("/school-consultation", response_model=SchoolConsultationResponse)
async def post_school_consultation(
    body: SchoolConsultationBody,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_optional),
) -> SchoolConsultationResponse:
    """Forward school consultation inquiry to configured WeCom destinations.

    Available both signed-in (Thinking Coins school tab) and anonymous (`/auth` contact).
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "school_consultation",
        identifier,
        max_requests=3,
        window_seconds=3600,
    )

    org_name: str | None = None
    if current_user is not None:
        org = await _load_org(current_user)
        if org is not None:
            org_name_raw = getattr(org, "name", None)
            if isinstance(org_name_raw, str) and org_name_raw.strip():
                org_name = org_name_raw.strip()

    note = body.note or None
    result = await send_school_consult_notification(
        name=body.name,
        phone=body.phone,
        organization=body.organization,
        note=note,
        topics=body.topics,
        user=current_user,
        org_name=org_name,
    )
    status_code, detail = map_notify_result_to_http_status(result)
    if status_code != 200:
        raise HTTPException(status_code=status_code, detail=detail)
    return SchoolConsultationResponse(ok=True)


@router.get("/plans", response_model=PublishedPlansResponse)
async def get_published_plans(
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    _current_user: User = Depends(get_current_user),
) -> PublishedPlansResponse:
    """Plans the upgrade page and checkout are allowed to sell."""
    if not feature_thinking_coins_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    plans = await load_published_plans(db)
    return PublishedPlansResponse(plans=[PublishedPlanOut(**plan.public_dict()) for plan in plans])


@router.post("/alipay-topup", response_model=AlipayTopupResponse)
async def post_alipay_topup(
    request: Request,
    body: Optional[AlipayTopupBody] = None,
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
) -> AlipayTopupResponse:
    """Create a pending order. Coins land after the PC website checkout notify or trade query."""
    if not feature_thinking_coins_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    require_markets_enabled()
    org = await _load_org(current_user)
    if not user_eligible_for_thinking_coins(current_user, org):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Thinking coins are not available for this account",
        )
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "thinking_coin_alipay_topup",
        identifier,
        max_requests=60,
        window_seconds=3600,
    )
    cfg = load_alipay_config()
    if cfg is None or not cfg.notify_base_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Alipay is not configured",
        )
    plan_key = body.plan_key if body is not None else "pack"
    try:
        order = await create_topup_order(db, user_id=int(current_user.id), plan_key=plan_key)
    except PlanUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Plan is not available") from exc
    listing = await db.get(MarketListing, order.listing_id)
    coins = coins_from_listing(listing)
    return AlipayTopupResponse(
        order_id=order.id,
        amount_minor=order.amount_minor,
        coins=coins if coins is not None else 0,
    )


@router.get("/orders", response_model=list[PersonalOrderOut])
async def list_personal_orders(
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=100),
) -> list[PersonalOrderOut]:
    """List the caller's payment records without requiring FEATURE_MARKETS.

    Listing titles live on ``market_listings``, which buyers cannot read under
    row-level security. System mode loads those titles; the query still filters
    to the signed-in user.
    """
    if not feature_thinking_coins_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    org = await _load_org(current_user)
    if not user_eligible_for_thinking_coins(current_user, org):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Thinking coins are not available for this account",
        )
    # The request session is pinned to the buyer. Listing rows are admin-only,
    # so re-bind this transaction before the join or titles come back empty.
    await apply_rls_context_async(db, RlsContext.system_bootstrap())
    rows = await MarketOrderRepository(db).list_for_user(int(current_user.id), limit=limit)
    return [_personal_order_out(row) for row in rows]


async def _require_coupon_redeemer(
    request: Request,
    current_user: User,
    *,
    rate_key: str,
) -> None:
    if not feature_thinking_coins_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    org = await _load_org(current_user)
    if not user_eligible_for_thinking_coins(current_user, org):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Thinking coins are not available for this account",
        )
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        rate_key,
        identifier,
        max_requests=30,
        window_seconds=3600,
    )


def _raise_coupon_http(exc: CouponRedeemError) -> NoReturn:
    http_status, detail = _COUPON_ERROR_STATUS.get(
        exc.code,
        (status.HTTP_400_BAD_REQUEST, "Invalid coupon code"),
    )
    raise HTTPException(status_code=http_status, detail=detail) from None


@router.post("/redeem/preview", response_model=CouponPreviewResponse)
async def post_preview_coupon(
    body: CouponRedeemBody,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> CouponPreviewResponse:
    """Look up a redeemable code so the client can show the gift card before spending it."""
    await _require_coupon_redeemer(
        request,
        current_user,
        rate_key="thinking_coin_coupon_preview",
    )
    try:
        coupon = await preview_coupon(code=body.code)
    except CouponRedeemError as exc:
        _raise_coupon_http(exc)
    return CouponPreviewResponse(
        code=coupon.code,
        coins=int(coupon.coins),
        note=coupon.note,
        expires_at=coupon.expires_at.isoformat() if coupon.expires_at is not None else None,
    )


@router.post("/redeem", response_model=CouponRedeemResponse)
async def post_redeem_coupon(
    body: CouponRedeemBody,
    request: Request,
    _catalog_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
) -> CouponRedeemResponse:
    """Redeem a one-time coupon into the caller's persistent thinking-coin balance."""
    await _require_coupon_redeemer(
        request,
        current_user,
        rate_key="thinking_coin_coupon_redeem",
    )
    try:
        coins = await redeem_coupon(user_id=int(current_user.id), code=body.code)
    except CouponRedeemError as exc:
        _raise_coupon_http(exc)
    balance = await get_balance(db, int(current_user.id))
    return CouponRedeemResponse(coins=coins, balance=balance)
