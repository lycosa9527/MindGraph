"""Admin Statistics Endpoints.

Admin-only statistics endpoints:
- GET /admin/stats - Get system statistics
- GET /admin/token-stats - Get detailed token usage statistics

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
from datetime import timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.functions import coalesce as sa_coalesce
from sqlalchemy.sql.functions import sum as sa_sum

from config.database import get_async_db
from models.domain.auth import Organization, User
from models.domain.messages import Language, Messages
from models.domain.token_usage import TokenUsage
from services.admin.org_public_subdomain import public_subdomain_list_field
from services.admin.platform_activity_stats import (
    empty_platform_activity_stats,
    load_platform_activity_stats,
)
from services.auth.school_dashboard_logger import (
    get_school_dashboard_logger,
    school_dashboard_extra,
)
from services.showcase.staff_permissions import (
    load_user_showcase_permissions,
    showcase_panel_capabilities,
)
from services.utils.error_types import DATABASE_ERRORS
from utils.auth import get_current_user, get_user_role, is_admin, is_management_panel_user
from utils.auth.admin_panel_permissions import (
    CAP_PANEL_ACCESS,
    CAP_TAB_SHOWCASE_VIEW,
    user_panel_capabilities,
)
from utils.auth.admin_scope import (
    AdminScope,
    assert_panel_org_readable,
    invitation_code_for_panel_scope,
    panel_read_only_for_user,
)
from utils.auth.expert_invited_org_ids import load_bound_org_ids
from utils.auth.roles import is_regional_expert
from utils.auth.mindbot_token_stats import (
    add_service_period,
    add_token_period,
    aggregate_mindbot_token_totals,
    aggregate_mindbot_tokens_by_org,
    merge_org_token_stats,
)
from utils.auth.api_key_usage_stats import (
    GENERATE_DINGTALK_ENDPOINT,
    GENERATE_TEXT_TO_IMAGE_ENDPOINT,
    count_successful_endpoint_calls,
)
from utils.auth.school_tier import school_dashboard_quotas_payload
from utils.auth.token_stats_queries import token_usage_excluding_mindbot_copy

from ..dependencies import (
    get_language_dependency,
    require_admin_stats_read,
    require_school_dashboard_read,
)
from ..helpers import get_beijing_now, get_beijing_today_start_utc
from .school_scope import resolve_school_dashboard_org_id_scoped
from .stats_helpers import build_admin_token_rankings as _build_admin_token_rankings
from .stats_helpers import platform_user_clause
from .stats_helpers import sql_count_column as _sql_count
from .stats_helpers import token_stats_by_org_today as _token_stats_by_org_today
from .stats_helpers import (
    top_users_by_tokens_all_time,
)
from .stats_helpers import top_users_by_tokens_today as _top_users_by_tokens_today

logger = logging.getLogger(__name__)

router = APIRouter()


def _school_invitation_code_for_scope(scope: AdminScope, org: Organization) -> str:
    """Regional experts see invitation codes for bound schools and schools they invited."""
    return invitation_code_for_panel_scope(
        scope,
        org.invitation_code,
        getattr(org, "invited_by_user_id", None),
        int(org.id),
    )


@router.get("/admin/status")
async def get_admin_status(current_user: User = Depends(get_current_user)) -> Dict[str, bool]:
    """
    Lightweight endpoint to check if current user is admin.

    This endpoint does NOT require admin access - it returns admin status for any authenticated user.
    Used by frontend to check admin status without making expensive stats queries.

    Returns:
        {"is_admin": true/false, "is_management_panel_user": true/false}
    """
    return {
        "is_admin": is_admin(current_user),
        "is_management_panel_user": is_management_panel_user(current_user),
    }


@router.get("/admin/capabilities")
async def get_admin_capabilities(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> Dict[str, Any]:
    """
    Management panel capabilities for the current user.

    Always returns 200 for authenticated users. Roles without panel access get
    empty capabilities and panel_access=false.
    """
    role = get_user_role(current_user)
    caps = set(user_panel_capabilities(current_user))
    sq_perms = await load_user_showcase_permissions(db, current_user)
    sq_caps = showcase_panel_capabilities(sq_perms)
    caps |= sq_caps
    org_id = getattr(current_user, "organization_id", None)
    bound_ids: list[int] | None = None
    if is_regional_expert(current_user) and getattr(current_user, "id", None) is not None:
        bound_ids = sorted(await load_bound_org_ids(int(current_user.id)))
    # Recommend-only Showcase grants must not open the management panel.
    panel_access = (
        CAP_PANEL_ACCESS in caps or is_management_panel_user(current_user) or CAP_TAB_SHOWCASE_VIEW in sq_caps
    )
    read_only = panel_read_only_for_user(current_user) if panel_access else False
    default_org_id = int(org_id) if org_id is not None else None
    if bound_ids:
        default_org_id = bound_ids[0]
    payload_org_ids: list[int] | None
    if bound_ids is not None:
        payload_org_ids = bound_ids
    elif org_id is not None and caps:
        payload_org_ids = [int(org_id)]
    else:
        payload_org_ids = None
    return {
        "role": role,
        "capabilities": sorted(caps),
        "org_ids": payload_org_ids,
        "read_only": read_only,
        "default_org_id": default_org_id,
        "panel_access": panel_access,
        "showcase_permissions": sorted(sq_perms),
    }


@router.get("/admin/stats", dependencies=[Depends(require_admin_stats_read)])
async def get_stats_admin(
    _request: Request,
    _scope: AdminScope = Depends(require_admin_stats_read),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    _lang: str = Depends(get_language_dependency),
) -> Dict[str, Any]:
    """Get system statistics (ADMIN ONLY)"""
    total_users = (await db.execute(select(_sql_count(User.id)).where(platform_user_clause()))).scalar_one()
    total_orgs = (await db.execute(select(_sql_count(Organization.id)))).scalar_one()

    # Use Beijing time for "today" calculations
    # Convert to UTC for database queries since timestamps are stored in UTC
    beijing_now = get_beijing_now()
    today_start = get_beijing_today_start_utc()
    # Calculate week_ago from today start (00:00:00) to match token-stats endpoint behavior
    beijing_today_start = beijing_now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = (beijing_today_start - timedelta(days=7)).astimezone(timezone.utc).replace(tzinfo=None)
    month_ago = (beijing_today_start - timedelta(days=30)).astimezone(timezone.utc).replace(tzinfo=None)
    recent_registrations = (
        await db.execute(
            select(_sql_count(User.id)).where(
                User.created_at >= today_start,
                platform_user_clause(),
            )
        )
    ).scalar_one()

    # Token usage stats (this week) - PER USER and PER ORGANIZATION tracking!
    token_stats = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}

    # Per-organization token usage (Beijing today) for dashboard ranking
    token_stats_by_org: Dict[str, Dict[str, Any]] = {}
    token_stats_by_org_mindgraph: Dict[str, Dict[str, Any]] = {}
    token_stats_by_org_mindmate: Dict[str, Dict[str, Any]] = {}
    top_users_by_tokens_today: list[Dict[str, Any]] = []
    token_rankings: Dict[str, Dict[str, Any]] = {}

    try:
        # Global token stats for past week
        week_token_stats = (
            await db.execute(
                select(
                    sa_sum(TokenUsage.input_tokens).label("input_tokens"),
                    sa_sum(TokenUsage.output_tokens).label("output_tokens"),
                    sa_sum(TokenUsage.total_tokens).label("total_tokens"),
                ).where(TokenUsage.created_at >= week_ago, TokenUsage.success, token_usage_excluding_mindbot_copy())
            )
        ).first()

        if week_token_stats:
            token_stats = {
                "input_tokens": int(week_token_stats.input_tokens or 0),
                "output_tokens": int(week_token_stats.output_tokens or 0),
                "total_tokens": int(week_token_stats.total_tokens or 0),
            }

        mindbot_week = await aggregate_mindbot_token_totals(db, created_since=week_ago)
        token_stats = add_token_period(token_stats, mindbot_week)

        token_stats_by_org = await _token_stats_by_org_today(db, today_start)
        token_stats_by_org_mindgraph = await _token_stats_by_org_today(db, today_start, "mindgraph")
        token_stats_by_org_mindmate = await _token_stats_by_org_today(db, today_start, "mindmate")
        mindbot_orgs_today = await aggregate_mindbot_tokens_by_org(db, today_start)
        token_stats_by_org = merge_org_token_stats(token_stats_by_org, mindbot_orgs_today)
        token_stats_by_org_mindmate = merge_org_token_stats(
            token_stats_by_org_mindmate,
            mindbot_orgs_today,
        )

        top_users_by_tokens_today = await _top_users_by_tokens_today(
            db,
            today_start,
            mask_phone=True,
            include_org_name=True,
        )

        token_rankings = await _build_admin_token_rankings(
            db,
            today_start=today_start,
            week_ago=week_ago,
            month_ago=month_ago,
        )

    except DATABASE_ERRORS as e:
        logger.debug("TokenUsage dashboard stats not available: %s", e)

    activity_stats = empty_platform_activity_stats()
    try:
        activity_stats = await load_platform_activity_stats(
            db,
            today_start_naive=today_start,
        )
    except DATABASE_ERRORS as e:
        logger.debug("Platform activity dashboard stats not available: %s", e)

    return {
        "total_users": total_users,
        "total_organizations": total_orgs,
        "recent_registrations": recent_registrations,
        "daily_active_users": activity_stats["daily_active_users"],
        "daily_token_consumption": activity_stats["daily_token_consumption"],
        "tokens_per_dau": activity_stats["tokens_per_dau"],
        "effective_tpd_ratio": activity_stats["effective_tpd_ratio"],
        "token_stats": token_stats,  # Global token stats
        "token_stats_by_org": token_stats_by_org,
        "token_stats_by_org_mindgraph": token_stats_by_org_mindgraph,
        "token_stats_by_org_mindmate": token_stats_by_org_mindmate,
        "top_users_by_tokens_today": top_users_by_tokens_today,
        "token_rankings": token_rankings,
    }


@router.get("/admin/stats/school")
async def get_school_stats(
    organization_id: Optional[int] = None,
    scope: AdminScope = Depends(require_school_dashboard_read),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
) -> Dict[str, Any]:
    """
    Get school-scoped statistics (ADMIN or MANAGER).

    Managers: organization_id must be their own org (or omitted to use their org).
    Admins: organization_id required to select which school to view.
    """
    effective_org_id = await resolve_school_dashboard_org_id_scoped(scope, organization_id, db, lang)

    org = (await db.execute(select(Organization).where(Organization.id == effective_org_id))).scalars().first()
    if not org:
        logger.warning(
            "[SchoolDashboard] organization missing for school stats",
            extra=school_dashboard_extra(
                event="school_stats_org_not_found",
                actor_id=scope.actor.id,
                org_id=effective_org_id,
            ),
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=Messages.error("organization_not_found", lang, effective_org_id),
        )

    today_start = get_beijing_today_start_utc()
    beijing_now = get_beijing_now()
    beijing_today_start = beijing_now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = (beijing_today_start - timedelta(days=7)).astimezone(timezone.utc).replace(tzinfo=None)

    total_users = (
        await db.execute(
            select(_sql_count(User.id)).where(
                User.organization_id == effective_org_id,
                platform_user_clause(),
            )
        )
    ).scalar_one()
    recent_registrations = (
        await db.execute(
            select(_sql_count(User.id)).where(
                User.organization_id == effective_org_id,
                User.created_at >= today_start,
                platform_user_clause(),
            )
        )
    ).scalar_one()

    token_stats = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    token_stats_by_org = {}
    users_by_org = {org.name: total_users}
    top_users = []

    try:
        week_token_stats = (
            await db.execute(
                select(
                    sa_sum(TokenUsage.input_tokens).label("input_tokens"),
                    sa_sum(TokenUsage.output_tokens).label("output_tokens"),
                    sa_sum(TokenUsage.total_tokens).label("total_tokens"),
                ).where(
                    TokenUsage.organization_id == effective_org_id,
                    TokenUsage.created_at >= week_ago,
                    TokenUsage.success,
                    token_usage_excluding_mindbot_copy(),
                )
            )
        ).first()

        if week_token_stats:
            token_stats = {
                "input_tokens": int(week_token_stats.input_tokens or 0),
                "output_tokens": int(week_token_stats.output_tokens or 0),
                "total_tokens": int(week_token_stats.total_tokens or 0),
            }

        mindbot_week = await aggregate_mindbot_token_totals(
            db,
            created_since=week_ago,
            organization_id=effective_org_id,
        )
        token_stats = add_token_period(token_stats, mindbot_week)

        org_today_stats = (
            await db.execute(
                select(
                    sa_coalesce(sa_sum(TokenUsage.input_tokens), 0).label("input_tokens"),
                    sa_coalesce(sa_sum(TokenUsage.output_tokens), 0).label("output_tokens"),
                    sa_coalesce(sa_sum(TokenUsage.total_tokens), 0).label("total_tokens"),
                    sa_coalesce(_sql_count(TokenUsage.id), 0).label("request_count"),
                ).where(
                    TokenUsage.organization_id == effective_org_id,
                    TokenUsage.success,
                    token_usage_excluding_mindbot_copy(),
                    TokenUsage.created_at >= today_start,
                )
            )
        ).first()

        org_bucket = {
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "request_count": 0,
        }
        if org_today_stats:
            org_bucket = {
                "input_tokens": int(org_today_stats.input_tokens or 0),
                "output_tokens": int(org_today_stats.output_tokens or 0),
                "total_tokens": int(org_today_stats.total_tokens or 0),
                "request_count": int(org_today_stats.request_count or 0),
            }
        mindbot_org_today = await aggregate_mindbot_token_totals(
            db,
            created_since=today_start,
            organization_id=effective_org_id,
        )
        org_bucket = add_token_period(org_bucket, mindbot_org_today)
        if org_bucket.get("total_tokens", 0) > 0:
            token_stats_by_org[org.name] = {
                "org_id": org.id,
                **org_bucket,
            }

        top_users = await _top_users_by_tokens_today(
            db,
            today_start,
            organization_id=effective_org_id,
            mask_phone=True,
        )
    except DATABASE_ERRORS as e:
        logger.debug("TokenUsage not available: %s", e)

    quotas = await school_dashboard_quotas_payload(db, org)

    return {
        "organization": {
            "id": org.id,
            "name": org.name,
            "code": org.code,
            "invitation_code": _school_invitation_code_for_scope(scope, org),
            **public_subdomain_list_field(org),
        },
        "total_users": total_users,
        "recent_registrations": recent_registrations,
        "token_stats": token_stats,
        "token_stats_by_org": token_stats_by_org,
        "users_by_org": users_by_org,
        "top_users": top_users,
        "quotas": quotas,
    }


@router.get("/admin/stats/school/token-stats")
async def get_school_token_stats(
    request: Request,
    organization_id: Optional[int] = None,
    scope: AdminScope = Depends(require_school_dashboard_read),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
) -> Dict[str, Any]:
    """
    Get token stats for a school (ADMIN or MANAGER).
    Same structure as /admin/token-stats with organization_id filter.
    """
    org_id = await resolve_school_dashboard_org_id_scoped(scope, organization_id, db, lang)
    return await get_token_stats_admin(
        _request=request,
        organization_id=org_id,
        scope=scope,
        db=db,
        lang=lang,
    )


@router.get("/admin/token-stats")
async def get_token_stats_admin(
    _request: Request,
    organization_id: Optional[int] = None,
    scope: AdminScope = Depends(require_admin_stats_read),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
) -> Dict[str, Any]:
    """Get detailed token usage statistics (ADMIN ONLY)

    If organization_id is provided, returns stats for that organization only.
    Otherwise returns global stats.

    Returns separate stats for:
    - mindgraph: Diagram generation and related features
    - mindmate: Web MindMate (Dify) plus DingTalk bot (MindBot / Dify) token usage
    - external_api_generations: Counts for diagram (/api/generate_dingtalk) and image
      (/api/generate-text-to-image) X-API-Key endpoints
    - dingtalk_generations: Alias of external_api_generations.diagram (backward compatible)
    """
    # Use Beijing time for "today" calculations
    # Convert to UTC for database queries since timestamps are stored in UTC
    beijing_now = get_beijing_now()
    today_start = get_beijing_today_start_utc()
    # Calculate week_ago and month_ago from today start (00:00:00) to match trends endpoint behavior
    # This ensures status cards match graph sums:
    # - "Past Week" = last 7 days from today 00:00:00 (includes today)
    # - "Past Month" = last 30 days from today 00:00:00 (includes today)
    # Example: If today is Jan 15 00:00:00:
    #   - week_ago = Jan 8 00:00:00 UTC
    #   - Query includes: Jan 8, 9, 10, 11, 12, 13, 14, 15 (8 days, including today)
    beijing_today_start = beijing_now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = (beijing_today_start - timedelta(days=7)).astimezone(timezone.utc).replace(tzinfo=None)
    month_ago = (beijing_today_start - timedelta(days=30)).astimezone(timezone.utc).replace(tzinfo=None)

    # Initialize default stats
    today_stats = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    week_stats = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    month_stats = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    total_stats = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    top_users = []
    top_users_today = []

    # Initialize breakdown by service type
    empty_breakdown = {
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "request_count": 0,
    }
    by_service = {
        "mindgraph": {
            "today": empty_breakdown.copy(),
            "week": empty_breakdown.copy(),
            "month": empty_breakdown.copy(),
            "total": empty_breakdown.copy(),
        },
        "mindmate": {
            "today": empty_breakdown.copy(),
            "week": empty_breakdown.copy(),
            "month": empty_breakdown.copy(),
            "total": empty_breakdown.copy(),
        },
    }
    # External API (X-API-Key): diagram vs image generation counts
    empty_ext = {"today": 0, "week": 0, "month": 0, "total": 0}
    external_api_generations = {
        "diagram": empty_ext.copy(),
        "image": empty_ext.copy(),
    }
    # Backward-compatible alias of diagram counts
    dingtalk_generations = empty_ext.copy()

    # Build base filter for organization if specified
    try:
        org_filter = []
        if organization_id:
            org = (await db.execute(select(Organization).where(Organization.id == organization_id))).scalars().first()
            if not org:
                sd_log = get_school_dashboard_logger(
                    logger,
                    actor_id=scope.actor.id,
                    org_id=organization_id,
                )
                sd_log.warning(
                    "[SchoolDashboard] organization not found for token stats",
                    extra={"sd_event": "token_stats_org_not_found"},
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=Messages.error("organization_not_found", lang, organization_id),
                )
            await assert_panel_org_readable(scope, int(organization_id), db, lang)
            org_filter.append(TokenUsage.organization_id == organization_id)

        # Today stats - sum all token usage today (including records with user_id=NULL)
        # Note: This includes API key usage without user_id, so it may be larger than sum of top users
        today_stmt = select(
            sa_sum(TokenUsage.input_tokens).label("input_tokens"),
            sa_sum(TokenUsage.output_tokens).label("output_tokens"),
            sa_sum(TokenUsage.total_tokens).label("total_tokens"),
        ).where(TokenUsage.created_at >= today_start, TokenUsage.success, token_usage_excluding_mindbot_copy())
        if org_filter:
            today_stmt = today_stmt.where(*org_filter)
        today_token_stats = (await db.execute(today_stmt)).first()

        # Also calculate today stats for authenticated users only (for comparison)
        today_user_stmt = select(
            sa_sum(TokenUsage.input_tokens).label("input_tokens"),
            sa_sum(TokenUsage.output_tokens).label("output_tokens"),
            sa_sum(TokenUsage.total_tokens).label("total_tokens"),
        ).where(
            TokenUsage.created_at >= today_start,
            TokenUsage.success,
            token_usage_excluding_mindbot_copy(),
            TokenUsage.user_id.isnot(None),
        )
        if org_filter:
            today_user_stmt = today_user_stmt.where(*org_filter)
        today_user_token_stats = (await db.execute(today_user_stmt)).first()

        if today_token_stats:
            today_stats = {
                "input_tokens": int(today_token_stats.input_tokens or 0),
                "output_tokens": int(today_token_stats.output_tokens or 0),
                "total_tokens": int(today_token_stats.total_tokens or 0),
            }

        # Verify consistency: sum of top users should not exceed authenticated user total
        if today_user_token_stats:
            authenticated_total = int(today_user_token_stats.total_tokens or 0)
            all_total = today_stats.get("total_tokens", 0)
            logger.debug(
                "Today token stats - All: %s, Authenticated users only: %s",
                all_total,
                authenticated_total,
            )

            if authenticated_total > all_total:
                logger.warning(
                    "Token count mismatch: Authenticated users (%s) > All users (%s)",
                    authenticated_total,
                    all_total,
                )

        # Past week stats
        week_stmt = select(
            sa_sum(TokenUsage.input_tokens).label("input_tokens"),
            sa_sum(TokenUsage.output_tokens).label("output_tokens"),
            sa_sum(TokenUsage.total_tokens).label("total_tokens"),
        ).where(TokenUsage.created_at >= week_ago, TokenUsage.success, token_usage_excluding_mindbot_copy())
        if org_filter:
            week_stmt = week_stmt.where(*org_filter)
        week_token_stats = (await db.execute(week_stmt)).first()

        if week_token_stats:
            week_stats = {
                "input_tokens": int(week_token_stats.input_tokens or 0),
                "output_tokens": int(week_token_stats.output_tokens or 0),
                "total_tokens": int(week_token_stats.total_tokens or 0),
            }

        # Past month stats
        month_stmt = select(
            sa_sum(TokenUsage.input_tokens).label("input_tokens"),
            sa_sum(TokenUsage.output_tokens).label("output_tokens"),
            sa_sum(TokenUsage.total_tokens).label("total_tokens"),
        ).where(TokenUsage.created_at >= month_ago, TokenUsage.success, token_usage_excluding_mindbot_copy())
        if org_filter:
            month_stmt = month_stmt.where(*org_filter)
        month_token_stats = (await db.execute(month_stmt)).first()

        if month_token_stats:
            month_stats = {
                "input_tokens": int(month_token_stats.input_tokens or 0),
                "output_tokens": int(month_token_stats.output_tokens or 0),
                "total_tokens": int(month_token_stats.total_tokens or 0),
            }

        # Total stats (all time)
        total_stmt = select(
            sa_sum(TokenUsage.input_tokens).label("input_tokens"),
            sa_sum(TokenUsage.output_tokens).label("output_tokens"),
            sa_sum(TokenUsage.total_tokens).label("total_tokens"),
        ).where(TokenUsage.success, token_usage_excluding_mindbot_copy())
        if org_filter:
            total_stmt = total_stmt.where(*org_filter)
        total_token_stats = (await db.execute(total_stmt)).first()

        if total_token_stats:
            total_stats = {
                "input_tokens": int(total_token_stats.input_tokens or 0),
                "output_tokens": int(total_token_stats.output_tokens or 0),
                "total_tokens": int(total_token_stats.total_tokens or 0),
            }

        mindbot_org_id = organization_id if organization_id else None
        mindbot_today = await aggregate_mindbot_token_totals(
            db,
            created_since=today_start,
            organization_id=mindbot_org_id,
        )
        today_stats = add_token_period(today_stats, mindbot_today)
        mindbot_week = await aggregate_mindbot_token_totals(
            db,
            created_since=week_ago,
            organization_id=mindbot_org_id,
        )
        week_stats = add_token_period(week_stats, mindbot_week)
        mindbot_month = await aggregate_mindbot_token_totals(
            db,
            created_since=month_ago,
            organization_id=mindbot_org_id,
        )
        month_stats = add_token_period(month_stats, mindbot_month)
        mindbot_total = await aggregate_mindbot_token_totals(
            db,
            organization_id=mindbot_org_id,
        )
        total_stats = add_token_period(total_stats, mindbot_total)

        # Service breakdown: MindGraph vs MindMate
        # Query stats grouped by request_type for different time periods
        async def get_service_stats(date_filter=None):
            """Get stats grouped by service type (mindgraph vs mindmate)"""
            stmt = select(
                TokenUsage.request_type,
                sa_sum(TokenUsage.input_tokens).label("input_tokens"),
                sa_sum(TokenUsage.output_tokens).label("output_tokens"),
                sa_sum(TokenUsage.total_tokens).label("total_tokens"),
                _sql_count(TokenUsage.id).label("request_count"),
            ).where(TokenUsage.success, token_usage_excluding_mindbot_copy())

            if date_filter is not None:
                stmt = stmt.where(TokenUsage.created_at >= date_filter)
            if org_filter:
                stmt = stmt.where(*org_filter)

            return (await db.execute(stmt.group_by(TokenUsage.request_type))).all()

        # Get breakdown for each time period
        for period, date_filter in [
            ("today", today_start),
            ("week", week_ago),
            ("month", month_ago),
            ("total", None),
        ]:
            service_results = await get_service_stats(date_filter)
            for result in service_results:
                request_type = result.request_type or "unknown"
                # Map request_type to service category
                if request_type == "mindmate":
                    service = "mindmate"
                else:
                    service = "mindgraph"

                by_service[service][period]["input_tokens"] += int(result.input_tokens or 0)
                by_service[service][period]["output_tokens"] += int(result.output_tokens or 0)
                by_service[service][period]["total_tokens"] += int(result.total_tokens or 0)
                by_service[service][period]["request_count"] += int(result.request_count or 0)

            mindbot_period = await aggregate_mindbot_token_totals(
                db,
                created_since=date_filter,
                organization_id=mindbot_org_id,
            )
            by_service["mindmate"][period] = add_service_period(
                by_service["mindmate"][period],
                mindbot_period,
            )

        org_id_for_ext = int(organization_id) if organization_id else None
        for d_key, d_since in (
            ("today", today_start),
            ("week", week_ago),
            ("month", month_ago),
            ("total", None),
        ):
            diagram_count = await count_successful_endpoint_calls(
                db,
                GENERATE_DINGTALK_ENDPOINT,
                created_since=d_since,
                organization_id=org_id_for_ext,
            )
            image_count = await count_successful_endpoint_calls(
                db,
                GENERATE_TEXT_TO_IMAGE_ENDPOINT,
                created_since=d_since,
                organization_id=org_id_for_ext,
            )
            external_api_generations["diagram"][d_key] = diagram_count
            external_api_generations["image"][d_key] = image_count
            dingtalk_generations[d_key] = diagram_count

        top_users = await top_users_by_tokens_all_time(
            db,
            organization_id=organization_id,
            mask_phone=True,
        )

        top_users_today = await _top_users_by_tokens_today(
            db,
            today_start,
            organization_id=organization_id,
            mask_phone=True,
            include_org_name=True,
            include_io_tokens=True,
        )

        # Verify consistency: sum of top 10 users today should not exceed authenticated user total
        if today_user_token_stats and top_users_today:
            authenticated_total = int(today_user_token_stats.total_tokens or 0)
            top10_sum = sum(user["total_tokens"] for user in top_users_today)
            all_total = today_stats.get("total_tokens", 0)

            logger.debug(
                "Today token verification - All: %s, Authenticated: %s, Top 10 sum: %s",
                all_total,
                authenticated_total,
                top10_sum,
            )

            if top10_sum > authenticated_total:
                logger.warning(
                    "Token count mismatch: Top 10 users sum (%s) > Authenticated users total (%s)",
                    top10_sum,
                    authenticated_total,
                )
            if authenticated_total > all_total:
                logger.warning(
                    "Token count mismatch: Authenticated users (%s) > All users (%s)",
                    authenticated_total,
                    all_total,
                )

    except DATABASE_ERRORS as e:
        logger.error("Error loading token stats: %s", e, exc_info=True)

    return {
        "today": today_stats,
        "past_week": week_stats,
        "past_month": month_stats,
        "total": total_stats,
        "top_users": top_users,
        "top_users_today": top_users_today,
        "by_service": by_service,  # MindGraph vs MindMate breakdown
        "external_api_generations": external_api_generations,
        "dingtalk_generations": dingtalk_generations,
    }
