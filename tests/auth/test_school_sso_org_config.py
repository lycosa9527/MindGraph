"""Per-organization school SSO config helpers."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.domain.auth import Organization
from models.domain.school_sso import OrganizationSchoolSsoConfig
from services.auth.school_sso.org_config import (
    https_oauth_url,
    normalize_school_sso_slug,
    org_portal_name,
    resolve_school_oauth_settings,
    settings_from_org_row,
)
from services.auth.school_sso.org_config_admin import admin_sso_payload


def test_normalize_school_sso_slug_accepts_gxzh() -> None:
    """雁南小学 keeps the registered gxzh slug."""
    assert normalize_school_sso_slug("GXZH") == "gxzh"
    assert normalize_school_sso_slug("bayi") == ""
    assert normalize_school_sso_slug("yannan_school") == ""
    assert normalize_school_sso_slug("a") == ""


def test_https_oauth_url_requires_https() -> None:
    """Admin paste fields reject http and relative URLs."""
    assert https_oauth_url("https://apitest.iclass30.com/oauth/authorize") == (
        "https://apitest.iclass30.com/oauth/authorize"
    )
    assert https_oauth_url("http://apitest.iclass30.com/oauth/authorize") == ""
    assert https_oauth_url("/oauth/authorize") == ""
    assert https_oauth_url("https:///school.example/authorize") == ""
    assert https_oauth_url("https://school.example:bad/authorize") == ""
    assert https_oauth_url("https://school.example/authorize#part") == ""


def test_settings_from_org_row_joins_the_organization() -> None:
    """An enabled org client logs teachers into that organization."""
    row = OrganizationSchoolSsoConfig(
        organization_id=42,
        enabled=True,
        slug="gxzh",
        authorize_url="https://school.example/oauth/authorize",
        token_url="https://school.example/oauth/token",
        userinfo_url="https://school.example/oauth/userinfo",
        client_id="school-client",
        client_secret="school-secret",
        scope="openid profile",
    )
    org = Organization(
        id=42,
        code="YN-001",
        name="雁南小学",
        display_name="雁南小学实操培训",
    )
    settings = settings_from_org_row(row, org)
    assert settings is not None
    assert settings.slug == "gxzh"
    assert settings.org_id == 42
    assert settings.org_name == "雁南小学实操培训"
    assert org_portal_name(org) == "雁南小学实操培训"
    assert settings.org_code == "YN-001"
    row.enabled = False
    assert settings_from_org_row(row, org) is None


def test_admin_payload_hides_the_client_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """The admin form never receives the stored secret."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://test.mindspringedu.com")
    row = OrganizationSchoolSsoConfig(
        organization_id=7,
        enabled=True,
        slug="gxzh",
        client_id="school-client",
        client_secret="school-secret",
        scope="openid profile",
    )
    payload = admin_sso_payload(7, row, "https://test.mindspringedu.com/")
    assert payload["client_secret_set"] is True
    assert "client_secret" not in payload
    assert payload["login_url"] == "https://test.mindspringedu.com/sso/gxzh"
    assert payload["callback_url"] == "https://test.mindspringedu.com/sso/gxzh/callback"
    assert payload["locked"] is False
    org = Organization(id=7, code="YN-001", name="雁南小学", sso_locked=True)
    locked_payload = admin_sso_payload(7, row, "https://test.mindspringedu.com/", org)
    assert locked_payload["locked"] is True


@pytest.mark.asyncio
async def test_resolve_ignores_a_disabled_org_row() -> None:
    """A saved org row with the toggle off does not start school login."""
    row = OrganizationSchoolSsoConfig(
        organization_id=3,
        enabled=False,
        slug="gxzh",
        client_id="db-client",
        client_secret="db-secret",
    )
    session = MagicMock()
    session.get = AsyncMock(return_value=None)
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=None)
    with (
        patch("services.auth.school_sso.org_config.system_rls_session", return_value=context),
        patch(
            "services.auth.school_sso.org_config.load_org_sso_row_by_slug",
            AsyncMock(return_value=row),
        ),
    ):
        assert await resolve_school_oauth_settings("gxzh") is None
