"""
Shared SQL helpers for admin token statistics and trends.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Optional, TypedDict

from sqlalchemy import func, or_
from sqlalchemy.sql.elements import ColumnElement

from models.domain.token_usage import TokenUsage

BEIJING_TIMEZONE = timezone(timedelta(hours=8))
MINDBOT_TOKEN_ENDPOINT = "/internal/mindbot"


def beijing_date_key(now: Optional[datetime] = None) -> str:
    """Compact Beijing calendar date for Redis daily token keys (YYYYMMDD)."""
    beijing_now = now if now is not None else datetime.now(BEIJING_TIMEZONE)
    if beijing_now.tzinfo is None:
        beijing_now = beijing_now.replace(tzinfo=BEIJING_TIMEZONE)
    else:
        beijing_now = beijing_now.astimezone(BEIJING_TIMEZONE)
    return beijing_now.strftime("%Y%m%d")


def get_beijing_today_start_utc(now: Optional[datetime] = None) -> datetime:
    """Today's start (00:00 Beijing) as naive UTC for ``token_usage`` queries."""
    beijing_now = now if now is not None else datetime.now(BEIJING_TIMEZONE)
    if beijing_now.tzinfo is None:
        beijing_now = beijing_now.replace(tzinfo=BEIJING_TIMEZONE)
    else:
        beijing_now = beijing_now.astimezone(BEIJING_TIMEZONE)
    beijing_today_start = beijing_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return beijing_today_start.astimezone(timezone.utc).replace(tzinfo=None)


def utc_to_beijing_iso(utc_dt: Optional[datetime]) -> Optional[str]:
    """Convert UTC datetime to Beijing time ISO string."""
    if not utc_dt:
        return None
    if utc_dt.tzinfo is None:
        utc_dt_tz = utc_dt.replace(tzinfo=timezone.utc)
    else:
        utc_dt_tz = utc_dt
    beijing_dt = utc_dt_tz.astimezone(BEIJING_TIMEZONE)
    return beijing_dt.isoformat()


class BeijingPeriodStarts(TypedDict):
    """BeijingPeriodStarts helper."""

    today_start: datetime
    week_ago: datetime
    month_ago: datetime
    beijing_today_start: datetime


def token_usage_service_filter(service: Optional[str]) -> Optional[ColumnElement]:
    """Filter TokenUsage rows by MindGraph vs MindMate (matches token-stats breakdown)."""
    if service == "mindmate":
        return TokenUsage.request_type == "mindmate"
    if service == "mindgraph":
        return or_(
            TokenUsage.request_type != "mindmate",
            TokenUsage.request_type.is_(None),
        )
    return None


def apply_token_service_filter(stmt: Any, service: Optional[str]) -> Any:
    """Apply service filter to a SQLAlchemy select (trends endpoints)."""
    service_filter = token_usage_service_filter(service)
    if service_filter is not None:
        return stmt.where(service_filter)
    return stmt


def token_usage_excluding_mindbot_copy() -> ColumnElement:
    """Drop MindBot rows that admin totals already add from ``mindbot_usage_events``."""
    return or_(
        TokenUsage.endpoint_path.is_(None),
        TokenUsage.endpoint_path != MINDBOT_TOKEN_ENDPOINT,
    )


def beijing_calendar_day(column: Any) -> Any:
    """Naive UTC timestamp as a Beijing calendar date (UTC+8, no DST)."""
    return func.date(column + timedelta(hours=8))


def beijing_period_starts(beijing_now: datetime) -> BeijingPeriodStarts:
    """UTC cutoffs aligned with Beijing calendar day boundaries."""
    beijing_today_start = beijing_now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_start = beijing_today_start.astimezone(timezone.utc).replace(tzinfo=None)
    week_ago = (beijing_today_start - timedelta(days=7)).astimezone(timezone.utc).replace(tzinfo=None)
    month_ago = (beijing_today_start - timedelta(days=30)).astimezone(timezone.utc).replace(tzinfo=None)
    return {
        "today_start": today_start,
        "week_ago": week_ago,
        "month_ago": month_ago,
        "beijing_today_start": beijing_today_start,
    }


def utc_hour_bucket(column: Any) -> Any:
    """PostgreSQL hour bucket for UTC-naive timestamp columns."""
    return func.date_trunc("hour", column)


def utc_naive_hour_to_beijing_key(
    utc_hour: datetime | str,
    beijing_timezone: tzinfo = BEIJING_TIMEZONE,
) -> str:
    """Map a UTC hour bucket to Beijing hour string (YYYY-MM-DD HH:00:00)."""
    if isinstance(utc_hour, str):
        utc_hour = datetime.strptime(utc_hour, "%Y-%m-%d %H:00:00")
    if utc_hour.tzinfo is None:
        utc_hour = utc_hour.replace(tzinfo=timezone.utc)
    return utc_hour.astimezone(beijing_timezone).strftime("%Y-%m-%d %H:00:00")
