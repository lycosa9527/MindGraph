"""
Shared helpers for Markets Alipay integration.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from calendar import monthrange
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Optional
from urllib.parse import urlencode

from services.markets.alipay_settings import AlipayEnvConfig

PAGE_PAY_PRODUCT_CODE = "FAST_INSTANT_TRADE_PAY"
# Whole minutes, inside Alipay's 1m–15d range. An unpaid PC cashier closes with the trade.
PAGE_PAY_TIMEOUT_EXPRESS = "15m"
PAGE_PAY_SUBJECT_MAX = 256
_PAGE_PAY_SUBJECT_FORBIDDEN = ("/", "=", "&")


def page_pay_subject(raw: str) -> str:
    """Sanitize listing title for ``alipay.trade.page.pay`` subject (max 256)."""
    text = raw.strip()
    for char in _PAGE_PAY_SUBJECT_FORBIDDEN:
        text = text.replace(char, " ")
    return " ".join(text.split())[:PAGE_PAY_SUBJECT_MAX]


def markets_return_url(
    external_base: str,
    *,
    order_id: int | None = None,
    return_path: str = "/template",
    extra_query: Optional[Mapping[str, str]] = None,
) -> str | None:
    """Browser return after page pay. Payment result still comes from notify/query."""
    base = external_base.rstrip("/")
    if not base:
        return None
    path = return_path if return_path.startswith("/") else f"/{return_path}"
    query: dict[str, str] = {"alipay": "return"}
    if extra_query:
        query.update({key: value for key, value in extra_query.items() if value})
    if order_id is not None:
        query["order_id"] = str(order_id)
    return f"{base}{path}?{urlencode(query)}"


def minor_to_yuan_str(price_minor: int) -> str:
    """Minor to yuan str."""
    return f"{price_minor / 100.0:.2f}"


def yuan_str_to_minor(total_amount: str) -> Optional[int]:
    """Yuan str to minor."""
    try:
        value = Decimal(str(total_amount).strip())
    except (InvalidOperation, ValueError):
        return None
    return int((value * 100).quantize(Decimal("1")))


def get_notify_str(data: Mapping[str, Any], key: str) -> str | None:
    """Get notify str."""
    raw = data.get(key)
    if raw is None:
        return None
    if isinstance(raw, (list, tuple)) and raw:
        return str(raw[0])
    return str(raw)


def trade_notify_url(cfg: AlipayEnvConfig) -> str:
    """Trade notify url."""
    return f"{cfg.notify_base_url.rstrip('/')}/api/markets/payments/alipay/notify"


def verify_notify_app_id(params: Mapping[str, Any], cfg: AlipayEnvConfig) -> bool:
    """Verify notify app id."""
    app_id = get_notify_str(params, "app_id")
    return app_id is None or app_id == cfg.app_id


def verify_notify_seller_id(params: Mapping[str, Any], expected_seller_id: str) -> bool:
    """Accept a notice whose seller matches the app certificate PID.

    Agreement notices omit ``seller_id``. Public-key mode has no certificate
    PID, so there is nothing to compare.
    """
    if not expected_seller_id:
        return True
    seller_id = get_notify_str(params, "seller_id")
    return seller_id is None or seller_id == expected_seller_id


def verify_notify_amount(total_amount: str | None, expected_minor: int) -> bool:
    """Verify notify amount."""
    if total_amount is None:
        return False
    parsed = yuan_str_to_minor(total_amount)
    return parsed is not None and parsed == expected_minor


def add_billing_period(start: datetime, interval: str) -> datetime:
    """Advance ``start`` by one billing interval (month or year)."""
    if interval == "year":
        target_year = start.year + 1
        last_day = monthrange(target_year, start.month)[1]
        day = min(start.day, last_day)
        return start.replace(year=target_year, month=start.month, day=day)

    target_month = start.month + 1
    target_year = start.year
    if target_month > 12:
        target_month = 1
        target_year += 1
    last_day = monthrange(target_year, target_month)[1]
    day = min(start.day, last_day)
    return start.replace(year=target_year, month=target_month, day=day)


def listing_billing_interval(listing_extra: Optional[dict[str, Any]]) -> str:
    """Listing billing interval."""
    if not listing_extra:
        return "month"
    interval = listing_extra.get("interval")
    if isinstance(interval, str) and interval in ("month", "year"):
        return interval
    return "month"


def listing_execute_time(listing_extra: Optional[dict[str, Any]]) -> str:
    """Listing execute time."""
    if not listing_extra:
        return "08:00"
    execute_time = listing_extra.get("execute_time")
    if isinstance(execute_time, str) and execute_time:
        return execute_time
    return "08:00"


def utc_now_naive() -> datetime:
    """Utc now naive."""
    return datetime.now(UTC).replace(tzinfo=None)
