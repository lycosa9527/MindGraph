"""
Admin Router Aggregation
========================

Aggregates all admin sub-routers into a single router for easy inclusion in the main app.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from fastapi import APIRouter

from routers.features.showcase import admin as showcase

from . import (
    activity_log,
    api_keys,
    errors,
    expert_school_binding,
    feature_org_access,
    geolite,
    invites,
    kitty_llmops,
    llm_control,
    organization_mobile_branding,
    organization_oauth,
    organization_school_sso,
    organizations,
    performance,
    roles,
    school_feature_usage,
    school_invitation,
    school_seminars,
    school_user_activity,
    school_users,
    settings,
    stats,
    stats_trends,
    teacher_usage,
    teaching_design_template,
    thinking_coin_insight,
    thinking_coin_ops,
    thinking_coins,
    user_dropdown,
    user_activity,
    users,
)

# Create admin router aggregation
admin_router = APIRouter()

# Include all admin sub-routers
admin_router.include_router(activity_log.router)
admin_router.include_router(organizations.router)
admin_router.include_router(organization_mobile_branding.router)
admin_router.include_router(organization_oauth.router)
admin_router.include_router(organization_school_sso.router)
admin_router.include_router(expert_school_binding.router)
admin_router.include_router(invites.router)
admin_router.include_router(roles.router)
admin_router.include_router(users.router)
admin_router.include_router(school_invitation.router)
admin_router.include_router(school_users.router)
admin_router.include_router(school_user_activity.router)
admin_router.include_router(school_feature_usage.router)
admin_router.include_router(school_seminars.router)
admin_router.include_router(settings.router)
admin_router.include_router(stats.router)
admin_router.include_router(showcase.router)
admin_router.include_router(stats_trends.router)
admin_router.include_router(performance.router)
admin_router.include_router(errors.router)
admin_router.include_router(api_keys.router)
admin_router.include_router(teacher_usage.router)
admin_router.include_router(thinking_coins.router)
admin_router.include_router(thinking_coin_insight.router)
admin_router.include_router(thinking_coin_ops.router)
admin_router.include_router(teaching_design_template.router)
admin_router.include_router(user_dropdown.router)
admin_router.include_router(user_activity.router)
admin_router.include_router(feature_org_access.router)
admin_router.include_router(geolite.router)
admin_router.include_router(kitty_llmops.router)
admin_router.include_router(llm_control.router)

__all__ = ["admin_router"]
