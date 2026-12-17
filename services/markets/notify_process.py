"""Settle Alipay notifications and trade queries through one locked transaction."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Mapping

from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.markets import MarketOrder, MarketPayment, MarketSubscription
from repositories.markets_repo import MarketOrderRepository, MarketPaymentRepository, MarketSubscriptionRepository
from services.auth.thinking_coin.alipay_topup import credit_paid_topup_order, is_thinking_coin_topup_listing
from services.markets.alipay_common import (
    add_billing_period,
    get_notify_str,
    listing_billing_interval,
    utc_now_naive,
    verify_notify_amount,
    verify_notify_app_id,
    verify_notify_seller_id,
    yuan_str_to_minor,
)
from services.markets.alipay_notify import verify_async_notify
from services.markets.alipay_settings import AlipayEnvConfig
from services.markets.alipay_trade_query import alipay_trade_state, query_paid_trade_fields
from services.markets.checkout import cashier_deadline
from services.markets.entitlement_service import entitlement_expires_from_listing, grant_or_extend_entitlement

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Trade:
    """Provider identifiers shared by asynchronous delivery and signed trade queries."""

    merchant_no: str
    trade_no: str
    amount: str
    notify_id: str | None = None
    agreement_no: str | None = None

    def valid(self) -> bool:
        """Reject incomplete receipts instead of synthesizing payment identifiers."""
        return (
            0 < len(self.merchant_no) <= 64
            and 0 < len(self.trade_no) <= 64
            and len(self.notify_id or "") <= 128
            and len(self.agreement_no or "") <= 128
            and bool(self.amount)
        )


async def apply_trade_notify(session: AsyncSession, params: Mapping[str, Any], cfg: AlipayEnvConfig) -> str:
    """Acknowledge a payment only after its effects have committed."""
    if not verify_async_notify(params, cfg.alipay_public_key):
        logger.warning("[Markets] Notify rejected: invalid signature")
        return "fail"
    if not get_notify_str(params, "app_id") or not verify_notify_app_id(params, cfg):
        logger.warning("[Markets] Notify rejected: wrong app")
        return "fail"
    missing_seller = cfg.seller_id and not get_notify_str(params, "seller_id")
    if missing_seller or not verify_notify_seller_id(params, cfg.seller_id):
        logger.warning("[Markets] Notify rejected: wrong merchant")
        return "fail"
    status = get_notify_str(params, "trade_status")
    if status == "WAIT_BUYER_PAY":
        return "success"
    trade = _Trade(
        (get_notify_str(params, "out_trade_no") or "").strip(),
        (get_notify_str(params, "trade_no") or "").strip(),
        get_notify_str(params, "total_amount") or "",
        get_notify_str(params, "notify_id") or None,
        get_notify_str(params, "agreement_no") or None,
    )
    if not trade.valid() or status not in ("TRADE_SUCCESS", "TRADE_FINISHED", "TRADE_CLOSED"):
        return "fail"
    order = await MarketOrderRepository(session).lock_by_out_trade_no(trade.merchant_no)
    refund = _has_refund(params)
    if status == "TRADE_CLOSED" or refund:
        if order is None or not verify_notify_amount(trade.amount, order.amount_minor):
            return "fail"
        if order.alipay_trade_no and order.alipay_trade_no != trade.trade_no:
            return "fail"
        await _close_or_review(session, order, refund)
        return "success"
    if order is None:
        return await _settle_renewal(session, trade)
    return await _settle_order(session, order, trade)


def _has_refund(fields: Mapping[str, Any]) -> bool:
    """A partial refund can accompany an otherwise successful trade."""
    return bool(get_notify_str(fields, "gmt_refund")) or any(
        yuan_str_to_minor(get_notify_str(fields, key) or "") for key in ("refund_fee", "refund_amount")
    )


async def _close_or_review(session: AsyncSession, order: MarketOrder, refund: bool) -> None:
    """Distinguish unpaid closure from a refund. Never automatically debit spent coins."""
    if order.status == "paid" or refund:
        order.review_reason = "refund"
        logger.error("[Markets] Refund requires reconciliation order_id=%s", order.id)
    else:
        order.gateway_closed_at = order.gateway_closed_at or utc_now_naive()
    if order.status == "pending":
        order.status = "closed"
    order.next_query_at = None
    await session.commit()


async def _settle_order(session: AsyncSession, order: MarketOrder, trade: _Trade) -> str:
    """Process an order locked by merchant number, including late payments after local expiry."""
    if order.currency != "CNY" or order.amount_minor <= 0 or not verify_notify_amount(trade.amount, order.amount_minor):
        logger.error("[Markets] Settlement amount or currency mismatch order_id=%s", order.id)
        return "fail"
    if order.status == "paid":
        return "success" if order.alipay_trade_no == trade.trade_no else "fail"
    if order.status not in ("pending", "closed") or order.review_reason == "refund":
        return "fail"
    if order.gateway_closed_at is not None:
        order.review_reason = "payment_after_closure"
        await session.commit()
        logger.error("[Markets] Conflicting Alipay closure and payment order_id=%s", order.id)
        return "fail"
    if await MarketPaymentRepository(session).already_recorded(trade.trade_no, trade.notify_id):
        logger.error("[Markets] Conflicting payment identity order_id=%s", order.id)
        return "fail"
    listing = order.listing
    if listing is None or order.subscription_id is not None or trade.agreement_no:
        logger.error("[Markets] Invalid checkout listing order_id=%s", order.id)
        return "fail"
    topup = is_thinking_coin_topup_listing(listing)
    if (topup and order.access_days is not None) or (
        not topup and (order.granted_coins is not None or listing.listing_kind not in ("template", "course"))
    ):
        logger.error("[Markets] Checkout product and quote disagree order_id=%s", order.id)
        return "fail"
    now = utc_now_naive()
    _record_payment(session, order, trade, now)
    credited = 0
    if topup:
        credited = await credit_paid_topup_order(session, order)
    else:
        await grant_or_extend_entitlement(
            session,
            user_id=order.user_id,
            listing_id=order.listing_id,
            expires_at=_access_expiry(order, now),
            order_id=order.id,
        )
    await session.commit()
    if credited:
        logger.info("[ThinkingCoin] Alipay top-up credited order_id=%s coins=%s", order.id, credited)
    return "success"


def _access_expiry(order: MarketOrder, paid_at: datetime) -> datetime | None:
    if order.access_days is None:
        return entitlement_expires_from_listing(order.listing, paid_at=paid_at)
    return paid_at + timedelta(days=order.access_days) if order.access_days else None


def _record_payment(session: AsyncSession, order: MarketOrder, trade: _Trade, paid_at: datetime) -> None:
    order.status = "paid"
    order.alipay_trade_no = trade.trade_no
    order.paid_at = paid_at
    order.next_query_at = None
    order.review_reason = None
    session.add(MarketPayment(order_id=order.id, notify_id=trade.notify_id, trade_no=trade.trade_no))


async def fulfill_pending_order_from_query(
    session: AsyncSession,
    order_id: int,
    merchant_no: str,
    cfg: AlipayEnvConfig,
    body: dict[str, Any] | None,
    *,
    lease_until: datetime | None = None,
) -> MarketOrder:
    """Apply a completed gateway lookup without holding a lock during network I/O."""
    current = await MarketOrderRepository(session).lock_by_out_trade_no(merchant_no)
    if current is None or current.id != order_id:
        raise ValueError("Order disappeared during trade query")
    if current.status not in ("pending", "closed"):
        return current
    if lease_until is not None and current.next_query_at != lease_until:
        return current
    state = alipay_trade_state(body)
    if body and state in ("paid", "closed", "pending"):
        if body.get("out_trade_no") != current.out_trade_no or not _query_merchant_matches(body, cfg):
            logger.error("[Markets] Query identity mismatch order_id=%s", current.id)
            return current
        if "total_amount" in body and not verify_notify_amount(str(body["total_amount"]), current.amount_minor):
            logger.error("[Markets] Query amount mismatch order_id=%s", current.id)
            return current
        refund = _has_refund(body)
        if state == "closed" or refund:
            await _close_or_review(session, current, refund)
            return current
    if state == "paid" and body:
        fields = query_paid_trade_fields(body)
        if fields:
            trade = _Trade(current.out_trade_no, *fields)
            if trade.valid() and await _settle_order(session, current, trade) == "success":
                await session.refresh(current)
        return current
    if cashier_deadline(current.created_at) <= datetime.now(UTC):
        current.status = "closed"
        if state == "waiting":
            current.next_query_at = None
        await session.commit()
    return current


def _query_merchant_matches(body: Mapping[str, Any], cfg: AlipayEnvConfig) -> bool:
    """Trade queries can omit seller/app IDs; compare any that the gateway provides."""
    return ("seller_id" not in body or verify_notify_seller_id(body, cfg.seller_id)) and (
        "app_id" not in body or verify_notify_app_id(body, cfg)
    )


async def _settle_renewal(session: AsyncSession, trade: _Trade) -> str:
    """Only a known agreement can create a renewal without a local checkout."""
    if not trade.agreement_no:
        return "fail"
    sub = await MarketSubscriptionRepository(session).get_by_agreement_id(trade.agreement_no)
    if sub is None or not _valid_renewal(sub, trade):
        return "fail"
    # A previous delivery may have inserted the order while we waited for the agreement lock.
    existing = await MarketOrderRepository(session).lock_by_out_trade_no(trade.merchant_no)
    if existing is not None:
        if existing.subscription_id != sub.id or existing.status != "paid":
            return "fail"
        return await _settle_order(session, existing, trade)
    if await MarketPaymentRepository(session).already_recorded(trade.trade_no, trade.notify_id):
        return "fail"
    now = utc_now_naive()
    order = MarketOrder(
        user_id=sub.user_id,
        listing_id=sub.listing_id,
        subscription_id=sub.id,
        out_trade_no=trade.merchant_no,
        status="pending",
        amount_minor=sub.agreed_price_minor if sub.agreed_price_minor is not None else sub.listing.price_minor,
        currency="CNY",
    )
    session.add(order)
    await session.flush()
    _record_payment(session, order, trade, now)
    period_start = max(sub.current_period_end or now, now)
    interval = sub.agreed_interval or listing_billing_interval(sub.listing.extra_json)
    sub.current_period_end = add_billing_period(period_start, interval)
    sub.started_at = sub.started_at or now
    if sub.status != "cancelled":
        sub.status = "active"
    else:
        order.review_reason = "payment_after_cancellation"
        logger.error("[Markets] Payment after cancellation order_id=%s", order.id)
    await grant_or_extend_entitlement(
        session,
        user_id=sub.user_id,
        listing_id=sub.listing_id,
        expires_at=sub.current_period_end,
        order_id=order.id,
        subscription_id=sub.id,
    )
    await session.commit()
    return "success"


def _valid_renewal(sub: MarketSubscription, trade: _Trade) -> bool:
    listing = sub.listing
    if listing is None or listing.listing_kind != "subscription_plan" or listing.currency != "CNY":
        return False
    price = sub.agreed_price_minor if sub.agreed_price_minor is not None else listing.price_minor
    return sub.agreed_interval in (None, "month", "year") and verify_notify_amount(trade.amount, price)
