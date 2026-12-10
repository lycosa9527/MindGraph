"""Trial-user paid product names for the thinking-coin admin list."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

from models.domain.auth import Organization, User
from routers.auth.admin.thinking_coin_insight import _is_trial_user, paid_product_names
from utils.auth.role_constants import ROLE_PERSONAL_TRIAL, ROLE_TEACHER
from utils.auth.school_tier_defs import SCHOOL_TIER_STANDARD, SCHOOL_TIER_TRIAL


def test_paid_product_names_keep_recent_unique_titles() -> None:
    """The newest purchase stays first, and a repeated pack is listed once."""
    names = paid_product_names(["加量包", "思维币加油包", "加量包", "  ", None, "思维币加油包"])
    assert names == ["加量包", "思维币加油包"]


def test_trial_user_includes_school_trial_members() -> None:
    """User balances cover trial school members, not only personal_trial roles."""
    teacher = cast(User, SimpleNamespace(role=ROLE_TEACHER, organization_id=7))
    personal = cast(User, SimpleNamespace(role=ROLE_PERSONAL_TRIAL, organization_id=None))
    paid = cast(User, SimpleNamespace(role=ROLE_TEACHER, organization_id=8))
    trial_org = cast(Organization, SimpleNamespace(school_tier=SCHOOL_TIER_TRIAL, expires_at=None))
    paid_org = cast(Organization, SimpleNamespace(school_tier=SCHOOL_TIER_STANDARD, expires_at=None))
    assert _is_trial_user(personal, None) is True
    assert _is_trial_user(teacher, trial_org) is True
    assert _is_trial_user(paid, paid_org) is False
