"""Daily DAU / TPD trend series for the data-center overview charts.

Each Beijing day uses the same population and token rules as the headline
cards: classroom students are excluded, MindBot copies in ``token_usage``
are dropped, and MindBot event tokens are added back.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, TypedDict

from sqlalchemy import case, func, select, union
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.mindbot_usage import MindbotUsageEvent
from models.domain.token_usage import TokenUsage
from models.domain.user_activity_log import UserActivityLog
from models.domain.user_usage_activity import UserUsageActivity
from services.admin.platform_activity_stats import (
    LOGIN_ACTIVITY_TYPE,
    effective_tpd_ratio,
    platform_usage_user_clause,
    token_usage_total_expr,
    tokens_per_dau,
)
from utils.auth.mindbot_token_stats import (
    MINDBOT_USAGE_SUCCESS_CODES,
    mindbot_effective_total_expr,
)
from utils.auth.role_constants import ROLE_STUDENT
from utils.auth.token_stats_queries import (
    beijing_calendar_day,
    token_usage_excluding_mindbot_copy,
)

PLATFORM_ACTIVITY_TREND_METRICS = (
    "dau",
    "tpd",
    "tokens_per_dau",
    "effective_tpd_ratio",
)


class TokenDayTotals(TypedDict):
    """One Beijing day's platform token totals."""

    total: int
    input: int
    output: int
    effective: int


def empty_token_day() -> TokenDayTotals:
    """Zeroed token totals for a day with no usage."""
    return {"total": 0, "input": 0, "output": 0, "effective": 0}


def _day_key(value: Any) -> str:
    """YYYY-MM-DD for a SQL date or datetime."""
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def _dau_user_days_select(start_naive: datetime, start_aware: datetime):
    """Distinct platform user-days from login, last_login, usage, tokens, and MindBot."""
    login_days = (
        select(
            UserActivityLog.user_id.label("user_id"),
            beijing_calendar_day(UserActivityLog.created_at).label("day"),
        )
        .join(User, User.id == UserActivityLog.user_id)
        .where(
            UserActivityLog.activity_type == LOGIN_ACTIVITY_TYPE,
            UserActivityLog.created_at >= start_naive,
            User.role != ROLE_STUDENT,
        )
    )
    last_login_days = select(
        User.id.label("user_id"),
        beijing_calendar_day(User.last_login).label("day"),
    ).where(
        User.last_login >= start_naive,
        User.role != ROLE_STUDENT,
    )
    usage_days = (
        select(
            UserUsageActivity.user_id.label("user_id"),
            beijing_calendar_day(UserUsageActivity.created_at).label("day"),
        )
        .join(User, User.id == UserUsageActivity.user_id)
        .where(
            UserUsageActivity.created_at >= start_aware,
            User.role != ROLE_STUDENT,
        )
    )
    token_days = (
        select(
            TokenUsage.user_id.label("user_id"),
            beijing_calendar_day(TokenUsage.created_at).label("day"),
        )
        .join(User, User.id == TokenUsage.user_id)
        .where(
            TokenUsage.created_at >= start_naive,
            TokenUsage.user_id.is_not(None),
            User.role != ROLE_STUDENT,
            token_usage_excluding_mindbot_copy(),
        )
    )
    mindbot_days = (
        select(
            MindbotUsageEvent.linked_user_id.label("user_id"),
            beijing_calendar_day(MindbotUsageEvent.created_at).label("day"),
        )
        .join(User, User.id == MindbotUsageEvent.linked_user_id)
        .where(
            MindbotUsageEvent.created_at >= start_aware,
            MindbotUsageEvent.linked_user_id.is_not(None),
            User.role != ROLE_STUDENT,
        )
    )
    return union(login_days, last_login_days, usage_days, token_days, mindbot_days)


async def load_dau_by_day(
    db: AsyncSession,
    start_naive: datetime,
) -> dict[str, int]:
    """Count distinct platform users for each Beijing day since ``start_naive``."""
    start_aware = start_naive.replace(tzinfo=UTC)
    combined = _dau_user_days_select(start_naive, start_aware).subquery()
    rows = (await db.execute(select(combined.c.day, func.count().label("user_count")).group_by(combined.c.day))).all()
    counts: dict[str, int] = {}
    for row in rows:
        counts[_day_key(row.day)] = int(row.user_count or 0)
    return counts


def _add_token_day(target: dict[str, TokenDayTotals], day: str, row: Any) -> None:
    """Fold one grouped token row into the day map."""
    current = target.setdefault(day, empty_token_day())
    current["total"] += int(row.total_tokens or 0)
    current["input"] += int(row.input_tokens or 0)
    current["output"] += int(row.output_tokens or 0)
    current["effective"] += int(row.effective_tokens or 0)


async def load_tpd_by_day(
    db: AsyncSession,
    start_naive: datetime,
) -> dict[str, TokenDayTotals]:
    """Sum platform TPD, including failed calls, for each Beijing day."""
    start_aware = start_naive.replace(tzinfo=UTC)
    token_total = token_usage_total_expr()
    token_day = beijing_calendar_day(TokenUsage.created_at)
    token_rows = (
        await db.execute(
            select(
                token_day.label("day"),
                func.coalesce(func.sum(token_total), 0).label("total_tokens"),
                func.coalesce(func.sum(TokenUsage.input_tokens), 0).label("input_tokens"),
                func.coalesce(func.sum(TokenUsage.output_tokens), 0).label("output_tokens"),
                func.coalesce(
                    func.sum(case((TokenUsage.success.is_(True), token_total), else_=0)),
                    0,
                ).label("effective_tokens"),
            )
            .select_from(TokenUsage)
            .outerjoin(User, User.id == TokenUsage.user_id)
            .where(
                TokenUsage.created_at >= start_naive,
                token_usage_excluding_mindbot_copy(),
                platform_usage_user_clause(),
            )
            .group_by(token_day)
        )
    ).all()

    mindbot_total = mindbot_effective_total_expr()
    mindbot_success = MindbotUsageEvent.error_code.in_(MINDBOT_USAGE_SUCCESS_CODES)
    mindbot_day = beijing_calendar_day(MindbotUsageEvent.created_at)
    mindbot_rows = (
        await db.execute(
            select(
                mindbot_day.label("day"),
                func.coalesce(func.sum(mindbot_total), 0).label("total_tokens"),
                func.coalesce(func.sum(MindbotUsageEvent.prompt_tokens), 0).label("input_tokens"),
                func.coalesce(func.sum(MindbotUsageEvent.completion_tokens), 0).label("output_tokens"),
                func.coalesce(
                    func.sum(case((mindbot_success, mindbot_total), else_=0)),
                    0,
                ).label("effective_tokens"),
            )
            .select_from(MindbotUsageEvent)
            .outerjoin(User, User.id == MindbotUsageEvent.linked_user_id)
            .where(
                MindbotUsageEvent.created_at >= start_aware,
                platform_usage_user_clause(),
            )
            .group_by(mindbot_day)
        )
    ).all()

    totals: dict[str, TokenDayTotals] = {}
    for row in token_rows:
        _add_token_day(totals, _day_key(row.day), row)
    for row in mindbot_rows:
        _add_token_day(totals, _day_key(row.day), row)
    return totals


def build_platform_activity_trend(
    metric: str,
    date_list: list[Any],
    dau_by_day: dict[str, int],
    tpd_by_day: dict[str, TokenDayTotals],
) -> list[dict[str, Any]]:
    """Turn daily DAU and TPD maps into the requested chart series."""
    series: list[dict[str, Any]] = []
    for day in date_list:
        key = str(day)
        dau = dau_by_day.get(key, 0)
        tokens = tpd_by_day.get(key, empty_token_day())
        if metric == "dau":
            series.append({"date": key, "value": dau})
            continue
        if metric == "tpd":
            series.append(
                {
                    "date": key,
                    "value": tokens["total"],
                    "input": tokens["input"],
                    "output": tokens["output"],
                    "effective": tokens["effective"],
                }
            )
            continue
        if metric == "tokens_per_dau":
            series.append({"date": key, "value": tokens_per_dau(tokens["total"], dau)})
            continue
        series.append(
            {
                "date": key,
                "value": effective_tpd_ratio(tokens["effective"], tokens["total"]),
                "effective": tokens["effective"],
                "total": tokens["total"],
            }
        )
    return series


async def load_platform_activity_trend(
    db: AsyncSession,
    metric: str,
    date_list: list[Any],
    start_naive: datetime,
) -> list[dict[str, Any]]:
    """Load one DAU / TPD trend series for the dashboard chart."""
    needs_dau = metric in ("dau", "tokens_per_dau")
    needs_tpd = metric != "dau"
    dau_by_day = await load_dau_by_day(db, start_naive) if needs_dau else {}
    tpd_by_day = await load_tpd_by_day(db, start_naive) if needs_tpd else {}
    return build_platform_activity_trend(metric, date_list, dau_by_day, tpd_by_day)
