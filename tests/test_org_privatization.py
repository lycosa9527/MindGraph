"""Unit tests for derived organization privatization state."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast

from models.domain.auth import Organization
from routers.auth.admin.organization_dify import dify_list_fields
from routers.auth.admin.organization_mindmate_branding import mindmate_branding_list_fields
from routers.auth.org_profile import organization_session_payload
from utils.auth.org_privatization import org_privatization_list_field, organization_is_privatized
from utils.auth.school_tier_defs import SCHOOL_TIER_LITE, SCHOOL_TIER_PROFESSIONAL, SCHOOL_TIER_STANDARD


def _org(**fields: object) -> Organization:
    """Org."""
    defaults: dict[str, object] = {
        "school_tier": "trial",
        "expires_at": None,
        "mindmate_agent_name": "曲二智慧星",
        "mindmate_agent_avatar_url": "/static/org_mindmate_avatars/1/avatar.png",
        "dify_api_base_url": "http://172.21.16.16:8080/v1",
        "dify_api_key": "app-secret",
    }
    defaults.update(fields)
    return cast(Organization, SimpleNamespace(**defaults))


def test_trial_is_not_privatized_even_with_branding_and_dify() -> None:
    """体验版 stays public. Name, avatar, and the shared Dify key do not change that."""
    org = _org()
    assert organization_is_privatized(org) is False
    assert org_privatization_list_field(org) == {"is_privatized": False}


def test_missing_or_unknown_version_is_not_privatized() -> None:
    """A blank or unknown version is treated as 体验版."""
    assert organization_is_privatized(_org(school_tier=None)) is False
    assert organization_is_privatized(_org(school_tier="enterprise")) is False


def test_paid_versions_are_privatized_without_branding() -> None:
    """基础教研版, 标准教研版, and 校本共建版 are privatized on version alone."""
    bare: dict[str, object] = {
        "mindmate_agent_name": None,
        "mindmate_agent_avatar_url": None,
        "dify_api_base_url": None,
        "dify_api_key": None,
    }
    assert organization_is_privatized(_org(school_tier=SCHOOL_TIER_LITE, **bare)) is True
    assert organization_is_privatized(_org(school_tier=SCHOOL_TIER_STANDARD, **bare)) is True
    org = _org(school_tier=SCHOOL_TIER_PROFESSIONAL, **bare)
    assert organization_is_privatized(org) is True
    assert org_privatization_list_field(org) == {"is_privatized": True}


def test_expired_paid_version_is_not_privatized() -> None:
    """An ended subscription is 体验版, so the school is not privatized."""
    org = _org(
        school_tier=SCHOOL_TIER_STANDARD,
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )
    assert organization_is_privatized(org) is False


def test_admin_list_payload_follows_school_version() -> None:
    """Mirrors GET /admin/organizations for one 标准教研版 school."""
    org = _org(
        school_tier=SCHOOL_TIER_STANDARD,
        mindmate_agent_name="SchoolBot",
        mindmate_agent_avatar_url="/static/org_mindmate_avatars/5/avatar.png",
        dify_api_base_url=None,
        dify_api_key=None,
    )
    payload = {
        **dify_list_fields(org),
        **mindmate_branding_list_fields(org),
        **org_privatization_list_field(org),
    }
    assert payload["is_privatized"] is True
    assert payload["mindmate_agent_name"] == "SchoolBot"
    assert payload["dify_api_key_masked"] is None


def test_session_payload_hides_persona_on_trial_and_shows_it_when_paid() -> None:
    """Login and /me show the saved name only for a paid school version."""
    branded: dict[str, object] = {
        "id": 7,
        "code": "qj2",
        "name": "曲江二小",
        "display_name": "西安市曲江第二小学",
        "mindmate_agent_name": "曲二智慧星",
        "mindmate_agent_avatar_url": "/static/org_mindmate_avatars/7/avatar.png",
    }
    trial = organization_session_payload(_org(**branded))
    assert trial["mindmate_agent_name"] is None
    assert trial["mindmate_agent_avatar_url"] is None
    assert trial["school_tier"] == "trial"
    paid = organization_session_payload(_org(school_tier=SCHOOL_TIER_STANDARD, **branded))
    assert paid["mindmate_agent_name"] == "曲二智慧星"
    assert paid["mindmate_agent_avatar_url"]
    assert paid["school_tier"] == SCHOOL_TIER_STANDARD
