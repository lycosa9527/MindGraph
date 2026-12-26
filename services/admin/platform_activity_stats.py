"""Platform DAU / TPD cards for the data-center overview.

DAU is distinct non-student users who started or used the platform on the
Beijing calendar day: login, last_login, usage activity, token usage, or a
linked MindBot event. TPD is today's token total for the same platform
population, including failed calls, API-key rows, and unlinked MindBot
events. Classroom student accounts are excluded from both. Effective TPD
is the successful share of that total.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TypedDict

from sqlalchemy import case, func, or_, select, union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import CompoundSelect

from models.domain.auth import User
from models.domain.mindbot_usage import MindbotUsageEvent
from models.domain.token_usage import TokenUsage
from models.domain.user_activity_log import UserActivityLog
from models.domain.user_usage_activity import UserUsageActivity
from utils.auth.mindbot_token_stats import (
    MINDBOT_USAGE_SUCCESS_CODES,
    mindbot_effective_total_expr,
)
from utils.auth.role_constants import ROLE_STUDENT
from utils.auth.token_stats_queries import (
    get_beijing_today_start_utc,
    token_usage_excluding_mindbot_copy,
)

LOGIN_ACTIVITY_TYPE = "login"


class PlatformActivityStats(TypedDict):
    """Headline DAU / TPD values for GET /admin/stats."""

    daily_active_users: int
    daily_token_consumption: int
    tokens_per_dau: float
    effective_tpd_ratio: float


def empty_platform_activity_stats() -> PlatformActivityStats:
    """Zeroed payload used when the activity query cannot run."""
    return {
        "daily_active_users": 0,
        "daily_token_consumption": 0,
        "tokens_per_dau": 0.0,
        "effective_tpd_ratio": 0.0,
    }


def tokens_per_dau(tpd: int, dau: int) -> float:
    """Average tokens per daily active user; 0 when nobody was active."""
    if dau <= 0:
        return 0.0
    return round(tpd / dau, 1)


def effective_tpd_ratio(effective_tokens: int, total_tokens: int) -> float:
    """Successful token share as a 0–100 percentage; 0 when nothing was consumed."""
    if total_tokens <= 0:
        return 0.0
    ratio = (effective_tokens / total_tokens) * 100
    return round(min(max(ratio, 0.0), 100.0), 1)


def token_usage_total_expr() -> ColumnElement[int]:
    """TokenUsage total, using input + output when the stored total is empty."""
    return func.coalesce(
        func.nullif(TokenUsage.total_tokens, 0),
        func.coalesce(TokenUsage.input_tokens, 0) + func.coalesce(TokenUsage.output_tokens, 0),
        0,
    )


def platform_usage_user_clause() -> ColumnElement[bool]:
    """Keep unattributed rows and drop classroom student accounts."""
    return or_(User.id.is_(None), User.role != ROLE_STUDENT)


def _dau_user_ids_select(
    today_start_naive: datetime,
    today_start_aware: datetime,
) -> CompoundSelect:
    """Distinct platform users who started or used the product today."""
    login_ids = (
        select(UserActivityLog.user_id.label("user_id"))
        .join(User, User.id == UserActivityLog.user_id)
        .where(
            UserActivityLog.activity_type == LOGIN_ACTIVITY_TYPE,
            UserActivityLog.created_at >= today_start_naive,
            User.role != ROLE_STUDENT,
        )
    )
    last_login_ids = select(User.id.label("user_id")).where(
        User.last_login >= today_start_naive,
        User.role != ROLE_STUDENT,
    )
    usage_ids = (
        select(UserUsageActivity.user_id.label("user_id"))
        .join(User, User.id == UserUsageActivity.user_id)
        .where(
            UserUsageActivity.created_at >= today_start_aware,
            User.role != ROLE_STUDENT,
        )
    )
    token_ids = (
        select(TokenUsage.user_id.label("user_id"))
        .join(User, User.id == TokenUsage.user_id)
        .where(
            TokenUsage.created_at >= today_start_naive,
            TokenUsage.user_id.is_not(None),
            User.role != ROLE_STUDENT,
            token_usage_excluding_mindbot_copy(),
        )
    )
    mindbot_ids = (
        select(MindbotUsageEvent.linked_user_id.label("user_id"))
        .join(User, User.id == MindbotUsageEvent.linked_user_id)
        .where(
            MindbotUsageEvent.created_at >= today_start_aware,
            MindbotUsageEvent.linked_user_id.is_not(None),
            User.role != ROLE_STUDENT,
        )
    )
    return union(login_ids, last_login_ids, usage_ids, token_ids, mindbot_ids)


async def _count_dau(db: AsyncSession, today_start_naive: datetime) -> int:
    """Count today's distinct active platform users."""
    today_start_aware = today_start_naive.replace(tzinfo=UTC)
    combined = _dau_user_ids_select(today_start_naive, today_start_aware).subquery()
    result = await db.execute(select(func.count()).select_from(combined))
    return int(result.scalar_one() or 0)


async def _sum_token_usage_pair(
    db: AsyncSession,
    today_start_naive: datetime,
) -> tuple[int, int]:
    """Return today's platform TokenUsage total and successful total."""
    total_expr = token_usage_total_expr()
    effective_expr = case((TokenUsage.success.is_(True), total_expr), else_=0)
    stmt = (
        select(
            func.coalesce(func.sum(total_expr), 0),
            func.coalesce(func.sum(effective_expr), 0),
        )
        .select_from(TokenUsage)
        .outerjoin(User, User.id == TokenUsage.user_id)
        .where(
            TokenUsage.created_at >= today_start_naive,
            token_usage_excluding_mindbot_copy(),
            platform_usage_user_clause(),
        )
    )
    row = (await db.execute(stmt)).one()
    return int(row[0] or 0), int(row[1] or 0)


async def _sum_mindbot_token_pair(
    db: AsyncSession,
    today_start_aware: datetime,
) -> tuple[int, int]:
    """Return today's platform MindBot total and successful total."""
    total_expr = mindbot_effective_total_expr()
    success_clause = MindbotUsageEvent.error_code.in_(MINDBOT_USAGE_SUCCESS_CODES)
    effective_expr = case((success_clause, total_expr), else_=0)
    stmt = (
        select(
            func.coalesce(func.sum(total_expr), 0),
            func.coalesce(func.sum(effective_expr), 0),
        )
        .select_from(MindbotUsageEvent)
        .outerjoin(User, User.id == MindbotUsageEvent.linked_user_id)
        .where(
            MindbotUsageEvent.created_at >= today_start_aware,
            platform_usage_user_clause(),
        )
    )
    row = (await db.execute(stmt)).one()
    return int(row[0] or 0), int(row[1] or 0)


async def load_platform_activity_stats(
    db: AsyncSession,
    now_beijing: datetime | None = None,
    today_start_naive: datetime | None = None,
) -> PlatformActivityStats:
    """Load DAU, TPD, tokens per DAU, and the effective TPD ratio."""
    window_start = today_start_naive if today_start_naive is not None else get_beijing_today_start_utc(now_beijing)
    today_start_aware = window_start.replace(tzinfo=UTC)
    dau = await _count_dau(db, window_start)
    token_total, token_effective = await _sum_token_usage_pair(db, window_start)
    mindbot_total, mindbot_effective = await _sum_mindbot_token_pair(db, today_start_aware)
    tpd = token_total + mindbot_total
    effective = token_effective + mindbot_effective
    return {
        "daily_active_users": dau,
        "daily_token_consumption": tpd,
        "tokens_per_dau": tokens_per_dau(tpd, dau),
        "effective_tpd_ratio": effective_tpd_ratio(effective, tpd),
    }
