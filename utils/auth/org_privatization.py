"""
Derived organization privatization state for admin organization lists.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any

from models.domain.auth import Organization
from utils.auth.school_tier_defs import SCHOOL_TIER_TRIAL
from utils.auth.school_tier_effective import effective_school_tier_for_org


def organization_is_privatized(org: object) -> bool:
    """
    True when the school's effective version is a paid tier.

    体验版 (trial), including an expired subscription, is not privatized.
    基础教研版, 标准教研版, and 校本共建版 are. Agent name, avatar, and Dify
    credentials are not part of this check.
    """
    return effective_school_tier_for_org(org) != SCHOOL_TIER_TRIAL


def org_privatization_list_field(org: Organization) -> dict[str, Any]:
    """Serialized privatization flag for admin organization list payloads."""
    return {"is_privatized": organization_is_privatized(org)}
