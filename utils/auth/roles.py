"""
Role Checking for MindGraph
Author: lycosa9527
Made by: MindSpring Team

Functions to check user roles and permissions.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from config.settings import config
from services.redis.cache.redis_feature_org_access_cache import get_cached_map as _get_feature_access_map_cached

from utils.auth.admin_panel_permissions import is_management_panel_user
from utils.auth.env_superadmin import (
    is_env_configured_superadmin,
    phone_matches_admin_env_token,
)
from utils.auth.role_constants import (
    B2B_ORG_ROLES,
    C2C_CONSUMER_ROLES,
    LEGACY_ROLE_USER,
    PLATFORM_LEVEL_ROLES,
    ROLE_EXPERT,
    ROLE_REGIONAL_EXPERT,
    ROLE_PERSONAL_PAID,
    ROLE_PERSONAL_TRIAL,
    ROLE_PLATFORM_BD,
    ROLE_SUPERADMIN,
    SCHOOL_ADMIN_ROLES,
    STUDENT_ROLES,
    SUPERADMIN_ROLES,
    TEACHER_ROLES,
    normalize_role,
    role_in,
)

FEATURE_KEY_TO_CONFIG_ATTR = {
    "feature_showcase": "FEATURE_SHOWCASE",
    "feature_mind_classroom_slide_deck": "FEATURE_MIND_CLASSROOM_SLIDE_DECK",
    "feature_knowledge_space": "FEATURE_KNOWLEDGE_SPACE",
    "feature_library": "FEATURE_LIBRARY",
    "feature_smart_response": "FEATURE_SMART_RESPONSE",
    "feature_teacher_usage": "FEATURE_TEACHER_USAGE",
    "feature_workshop_chat": "FEATURE_WORKSHOP_CHAT",
    "feature_markets": "FEATURE_MARKETS",
    "feature_mindbot": "FEATURE_MINDBOT",
    "feature_mindmate_export": "FEATURE_MINDMATE_EXPORT",
    "feature_training": "FEATURE_TRAINING",
    "feature_certification": "FEATURE_CERTIFICATION",
    "feature_vod": "FEATURE_VOD",
    "feature_clip_teaching": "FEATURE_CLIP_TEACHING",
    "feature_ai_course_resource": "FEATURE_AI_COURSE_RESOURCE",
    "feature_student_learning_space": "FEATURE_STUDENT_LEARNING_SPACE",
    "feature_concept_map": "FEATURE_CONCEPT_MAP",
    "feature_mindagent": "FEATURE_MINDAGENT",
    "feature_teaching_workspace": "FEATURE_TEACHING_WORKSPACE",
}

# Keys whose Permissions UI is enforced by ``user_has_feature_access`` on the API.
FEATURE_KEYS_WITH_ORG_ACCESS = frozenset(
    {
        "feature_workshop_chat",
        "feature_mindbot",
        "feature_mindmate_export",
    }
)

# School admins do not auto-pass these (same grant path as teachers).
FEATURE_KEYS_SCHOOL_ADMIN_GRANT_GATED = frozenset(
    {
        "feature_mindbot",
        "feature_mindmate_export",
        "feature_workshop_chat",
    }
)


def is_superadmin(current_user) -> bool:
    """
    Full platform admin (超级管理员).

    Granted when role is superadmin (or legacy admin) or env admin tokens match.
    """
    if role_in(current_user, SUPERADMIN_ROLES):
        return True
    return is_env_configured_superadmin(current_user)


def is_admin(current_user) -> bool:
    """Alias for is_superadmin — full platform admin access."""
    return is_superadmin(current_user)


def is_platform_bd(current_user) -> bool:
    """Teaching researcher (教研员) — read-only global dashboard."""
    return role_in(current_user, frozenset({ROLE_PLATFORM_BD}))


def is_expert(current_user) -> bool:
    """Platform expert (专家) — B2B school invites (own orgs)."""
    return role_in(current_user, frozenset({ROLE_EXPERT}))


def is_regional_expert(current_user) -> bool:
    """Invited regional expert (特邀专家) — bound-school operations."""
    return role_in(current_user, frozenset({ROLE_REGIONAL_EXPERT}))


def is_bound_school_account(current_user) -> bool:
    """Expert or regional expert who may be bound to schools."""
    return is_expert(current_user) or is_regional_expert(current_user)


def is_platform_level(current_user) -> bool:
    """Any platform-tier role: superadmin, 教研员, expert, or 特邀专家."""
    if is_superadmin(current_user):
        return True
    return role_in(current_user, PLATFORM_LEVEL_ROLES)


def is_school_admin(current_user) -> bool:
    """School org admin (学校管理员), formerly manager."""
    return role_in(current_user, SCHOOL_ADMIN_ROLES)


def is_manager(current_user) -> bool:
    """Alias for is_school_admin — legacy name preserved for callers."""
    return is_school_admin(current_user)


def is_teacher(current_user) -> bool:
    """B2B school member (教师用户), formerly user."""
    return role_in(current_user, TEACHER_ROLES)


def is_student(current_user) -> bool:
    """Classroom Learning Space student account."""
    return role_in(current_user, STUDENT_ROLES)


def is_personal_trial(current_user) -> bool:
    """C-end trial account (个人体验账号)."""
    return role_in(current_user, frozenset({ROLE_PERSONAL_TRIAL}))


def is_personal_paid(current_user) -> bool:
    """C-end paid account (个人付费账号)."""
    return role_in(current_user, frozenset({ROLE_PERSONAL_PAID}))


def is_c2c_consumer(current_user) -> bool:
    """Personal consumer account (trial or paid)."""
    return role_in(current_user, C2C_CONSUMER_ROLES)


def is_b2b_org_member(current_user) -> bool:
    """School admin or teacher within a B2B organization."""
    return role_in(current_user, B2B_ORG_ROLES)


def is_admin_or_manager(current_user) -> bool:
    """
    Elevated org/platform admin access for shared admin routes.

    Superadmin and school_admin only — teaching researcher (platform_bd) and expert excluded.
    """
    return is_superadmin(current_user) or is_school_admin(current_user)


def can_moderate_workshop_channel(current_user, channel) -> bool:
    """
    Whether the user may remove or manage others' content in this channel.

    Superadmins act globally; school admins only within their organization.
    """
    ch_type = getattr(channel, "channel_type", None)
    if ch_type == "announce":
        return is_superadmin(current_user)
    if is_superadmin(current_user):
        return True
    if not is_school_admin(current_user):
        return False
    org_id = getattr(channel, "organization_id", None)
    user_org = getattr(current_user, "organization_id", None)
    return org_id is not None and org_id == user_org


def _global_feature_flag_enabled(feature_key: str) -> bool:
    """Global feature flag enabled."""
    attr = FEATURE_KEY_TO_CONFIG_ATTR.get(feature_key)
    if not attr:
        return True
    return bool(getattr(config, attr, False))


def _legacy_workshop_preview_or_open(feature_key: str, current_user) -> bool:
    """Legacy workshop preview or open.

    Empty ``WORKSHOP_CHAT_PREVIEW_ORG_IDS`` means the global flag alone
    grants access (same as other features with no Permissions row).
    """
    if feature_key != "feature_workshop_chat":
        return True
    return _workshop_preview_org_allows(current_user)


def _workshop_preview_org_allows(current_user) -> bool:
    """True when preview orgs are unset, or the user's org is on the list."""
    preview = config.WORKSHOP_CHAT_PREVIEW_ORG_IDS
    if not preview:
        return True
    org_id = getattr(current_user, "organization_id", None)
    return org_id is not None and org_id in preview


def _apply_workshop_preview_filter(feature_key: str, current_user, granted: bool) -> bool:
    """When preview orgs are set, Workshop Chat stays limited to those schools."""
    if feature_key != "feature_workshop_chat":
        return granted
    if not config.WORKSHOP_CHAT_PREVIEW_ORG_IDS:
        return granted
    return granted and _workshop_preview_org_allows(current_user)


async def user_has_feature_access(current_user, feature_key: str) -> bool:
    """
    Whether the user may use this feature (global FEATURE_* + DB rules).

    Superadmins always pass when the global flag is on. School admins pass for
    every feature except ``FEATURE_KEYS_SCHOOL_ADMIN_GRANT_GATED`` (MindBot,
    MindMate export, Workshop Chat): those use ``feature_access_*`` grants.
    Workshop Chat with no Permissions row follows the preview-org list when
    set, otherwise the global flag alone is enough.
    """
    if not _global_feature_flag_enabled(feature_key):
        return False
    if is_superadmin(current_user):
        return True
    if is_school_admin(current_user) and feature_key not in FEATURE_KEYS_SCHOOL_ADMIN_GRANT_GATED:
        return True
    doc = await _get_feature_access_map_cached() or {}
    entry = doc.get(feature_key)
    if entry is None:
        granted = _legacy_workshop_preview_or_open(feature_key, current_user)
    elif not entry.restrict:
        granted = True
    else:
        uid = getattr(current_user, "id", None)
        org_id = getattr(current_user, "organization_id", None)
        ok_user = uid is not None and uid in entry.user_ids
        ok_org = org_id is not None and org_id in entry.organization_ids
        granted = ok_user or ok_org
    return _apply_workshop_preview_filter(feature_key, current_user, granted)


async def can_access_workshop_chat(current_user) -> bool:
    """Workshop Chat gate: global flag, optional preview orgs, then DB grants."""
    return await user_has_feature_access(current_user, "feature_workshop_chat")


def get_user_role(current_user) -> str:
    """
    Return the canonical role slug for API responses.

    Env-configured admins resolve as superadmin even if DB role differs.
    """
    if is_superadmin(current_user):
        return ROLE_SUPERADMIN
    raw = getattr(current_user, "role", None) or LEGACY_ROLE_USER
    return normalize_role(raw)


__all__ = ["is_management_panel_user", "phone_matches_admin_env_token"]
