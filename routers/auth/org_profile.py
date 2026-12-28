"""
Organization fields embedded in auth user payloads (login, /me, register).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Optional

from services.auth.org_mindmate_avatar_cos import mindmate_avatar_url_for_client
from services.llm.org_custom_config import session_custom_llm_fields
from services.mindmate.chain_of_thought import organization_shows_chain_of_thought
from utils.auth.org_privatization import organization_is_privatized
from utils.auth.org_subscription import (
    effective_school_tier_for_org,
    is_org_subscription_expired,
)
from utils.auth.school_tier import (
    school_tier_features_for_no_org,
    school_tier_features_payload,
)


def _org_mindmate_agent_name(org) -> Optional[str]:
    """Org mindmate agent name."""
    if not org:
        return None
    raw = getattr(org, "mindmate_agent_name", None)
    if not raw:
        return None
    stripped = str(raw).strip()
    return stripped or None


def _org_mindmate_avatar_url(org) -> Optional[str]:
    """Org mindmate avatar url."""
    if not org:
        return None
    raw = getattr(org, "mindmate_agent_avatar_url", None)
    if not raw:
        return None
    return mindmate_avatar_url_for_client(str(raw))


def organization_session_payload(org, custom_llm: Optional[dict[str, Any]] = None) -> dict:
    """Build organization object for login, register, and /me responses."""
    llm_fields = custom_llm if custom_llm is not None else session_custom_llm_fields(org)
    if not org:
        return {
            "id": None,
            "code": None,
            "name": None,
            "display_name": None,
            "mindmate_agent_name": None,
            "mindmate_agent_avatar_url": None,
            "show_chain_of_thought": False,
            "school_tier": None,
            "school_tier_features": school_tier_features_for_no_org(),
            "subscription_expired": False,
            "sso_locked": False,
            **llm_fields,
        }
    display_raw = getattr(org, "display_name", None)
    display_stripped = (str(display_raw).strip() if display_raw else "") or None
    tier = effective_school_tier_for_org(org)
    show_persona = organization_is_privatized(org)
    return {
        "id": org.id,
        "code": org.code,
        "name": org.name,
        "display_name": display_stripped,
        "mindmate_agent_name": _org_mindmate_agent_name(org) if show_persona else None,
        "mindmate_agent_avatar_url": _org_mindmate_avatar_url(org) if show_persona else None,
        "show_chain_of_thought": organization_shows_chain_of_thought(org),
        "school_tier": tier,
        "school_tier_features": school_tier_features_payload(tier),
        "subscription_expired": is_org_subscription_expired(org),
        "sso_locked": bool(getattr(org, "sso_locked", False)),
        **llm_fields,
    }
