"""
Authentication Router Module
============================

Aggregates all authentication sub-routers into a single router for easy inclusion in the main app.
Exports router and utilities for use throughout the application.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from fastapi import APIRouter

# Import all sub-routers
from . import (
    avatar,
    avatar_image,
    canvas_input_device,
    client_shell_device,
    captcha,
    email,
    embed,
    library_demo,
    login,
    login_devices,
    login_hero,
    password,
    personal_llm,
    personal_token,
    phone,
    preferences,
    public,
    quick_access_specs,
    quick_register,
    registration,
    registration_overseas,
    school_sso,
    session,
    sms,
    tsec,
)
from .dingtalk_bind import router as dingtalk_bind_router
from .oauth import router as oauth_router
from . import thinking_coins
from .admin import admin_router
from .user_dropdown import router as user_dropdown_router
from .dependencies import (
    get_language_dependency,
    require_admin,
    require_admin_or_manager,
    require_global_dashboard_readonly,
    require_global_data_center_read,
    require_manager,
    require_mindbot_admin_access,
    require_school_admin,
    require_superadmin,
)

# Import utilities
from .helpers import (
    BEIJING_TIMEZONE,
    commit_user_with_retry,
    get_beijing_now,
    get_beijing_today_start_utc,
    set_auth_cookies,
    track_user_activity,
    utc_to_beijing_iso,
)

# Create main auth router
router = APIRouter()

# Include all sub-routers
router.include_router(public.router)
router.include_router(login_hero.router)
router.include_router(registration.router)
router.include_router(registration_overseas.router)
router.include_router(quick_register.router)
router.include_router(login.router)
router.include_router(school_sso.router)
router.include_router(login_devices.router)
router.include_router(sms.router)
router.include_router(email.router)
router.include_router(canvas_input_device.router)
router.include_router(client_shell_device.router)
router.include_router(captcha.router)
router.include_router(tsec.router)
router.include_router(password.router)
router.include_router(session.router)
router.include_router(preferences.router)
router.include_router(library_demo.router)
router.include_router(quick_access_specs.router)
router.include_router(avatar.router)
router.include_router(avatar_image.router)
router.include_router(phone.router)
router.include_router(personal_llm.router)
router.include_router(personal_token.router)
router.include_router(embed.router)
router.include_router(thinking_coins.router)
router.include_router(dingtalk_bind_router)
router.include_router(oauth_router)
router.include_router(user_dropdown_router)
router.include_router(admin_router)

# Export router and utilities
__all__ = [
    "router",
    "BEIJING_TIMEZONE",
    "get_beijing_now",
    "get_beijing_today_start_utc",
    "utc_to_beijing_iso",
    "track_user_activity",
    "set_auth_cookies",
    "commit_user_with_retry",
    "get_language_dependency",
    "require_admin",
    "require_superadmin",
    "require_school_admin",
    "require_admin_or_manager",
    "require_manager",
    "require_mindbot_admin_access",
    "require_global_data_center_read",
    "require_global_dashboard_readonly",
]
