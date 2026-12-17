"""
Build Alipay periodic agreement sign page (B2C subscription).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from datetime import date, time, timedelta
from typing import Any, Optional

from alipay.aop.api.domain.AlipayUserAgreementPageSignModel import AlipayUserAgreementPageSignModel
from alipay.aop.api.domain.PeriodRuleParams import PeriodRuleParams
from alipay.aop.api.exception.Exception import RequestException, ResponseException
from alipay.aop.api.request.AlipayUserAgreementPageSignRequest import AlipayUserAgreementPageSignRequest

from models.domain.markets import MarketListing, MarketSubscription
from services.markets.alipay_client import apply_cert_sns, build_alipay_client
from services.markets.alipay_common import (
    listing_billing_interval,
    listing_execute_time,
    minor_to_yuan_str,
    utc_now_naive,
)
from services.markets.alipay_settings import AlipayEnvConfig


def _sign_setting(listing: MarketListing, key: str, default: str) -> str:
    """Prefer a nonblank plan override to the merchant's default."""
    value = (listing.extra_json or {}).get(key)
    return value.strip() if isinstance(value, str) and value.strip() else default


def _first_charge_date(listing: MarketListing) -> str:
    """Alipay expects a calendar date, not the catalog's local HH:MM schedule."""
    now = utc_now_naive() + timedelta(hours=8)
    schedule = listing_execute_time(listing.extra_json)
    if ":" in schedule:
        target = time.fromisoformat(schedule)
        if target.tzinfo is not None:
            raise ValueError("Expected a local billing time in China")
        day = now.date() + timedelta(days=int(now.time() >= target))
        # Monthly deductions must also be possible in February.
        if day.day > 28:
            day = (day + timedelta(days=4)).replace(day=1)
    else:
        day = date.fromisoformat(schedule)
        if day < now.date() or day.day > 28:
            raise ValueError("Invalid first monthly deduction date")
    return day.isoformat()


def build_agreement_sign_form_html(
    *,
    cfg: AlipayEnvConfig,
    subscription: MarketSubscription,
    listing: MarketListing,
    external_logon_id: str,
    notify_url: str,
    return_url: Optional[str],
) -> str:
    """Return auto-submit HTML form for ``alipay.user.agreement.page.sign``."""
    if not subscription.external_agreement_no:
        raise ValueError("subscription.external_agreement_no is required")
    if subscription.status not in ("pending", "past_due") or subscription.alipay_agreement_id:
        raise ValueError("Subscription is not signable")
    if listing.id != subscription.listing_id or not listing.is_active or listing.listing_kind != "subscription_plan":
        raise ValueError("Invalid subscription plan")
    if listing.currency != "CNY" or listing.price_minor <= 0:
        raise ValueError("An agreement requires a positive CNY amount")

    interval = listing_billing_interval(listing.extra_json)
    period_rule = PeriodRuleParams()
    period_rule.period_type = "MONTH"
    period_rule.period = 12 if interval == "year" else 1
    period_rule.execute_time = _first_charge_date(listing)
    period_rule.single_amount = minor_to_yuan_str(listing.price_minor)

    model = AlipayUserAgreementPageSignModel()
    model.product_code = "GENERAL_WITHHOLDING"
    model.personal_product_code = _sign_setting(listing, "personal_product_code", cfg.personal_product_code)
    model.sign_scene = _sign_setting(listing, "sign_scene", cfg.sign_scene)
    model.external_agreement_no = subscription.external_agreement_no
    model.external_logon_id = external_logon_id[:100]
    model.sign_validity_period = "2m"
    model.period_rule_params = period_rule

    request = AlipayUserAgreementPageSignRequest(biz_model=model)
    request.notify_url = notify_url
    if return_url:
        request.return_url = return_url
    apply_cert_sns(request, cfg)

    try:
        html = build_alipay_client(cfg).page_execute(request, http_method="POST")
    except (RequestException, ResponseException, OSError, TypeError, ValueError, RuntimeError) as exc:
        raise RuntimeError("Alipay agreement form generation failed") from exc
    if not isinstance(html, str) or "<form" not in html.lower():
        raise RuntimeError("Alipay did not return an agreement form")
    return html


def listing_sign_metadata(listing: MarketListing) -> dict[str, Any]:
    """Listing sign metadata."""
    interval = listing_billing_interval(listing.extra_json)
    return {
        "interval": interval,
        "execute_time": listing_execute_time(listing.extra_json),
        "price_minor": listing.price_minor,
        "currency": listing.currency,
    }
