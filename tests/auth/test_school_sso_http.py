"""In-process HTTP smoke for school SSO portal and jump routes."""

from __future__ import annotations

import sys
from dataclasses import replace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers.auth.school_sso import router as portal_router
from routers.core.school_sso_pages import router as pages_router
from services.auth.school_sso.oauth_config import SchoolOAuthSettings
from services.auth.school_sso.bayi_adapter import BAYI_ADAPTER

_PAGES = sys.modules["routers.core.school_sso_pages"]

_WWW = "https://www.mindspringedu.com"
_GXZH_SETTINGS = SchoolOAuthSettings(
    slug="gxzh",  # gxzh is 雁南小学 (yannan)
    client_id="mg-yannan",
    client_secret="school-secret",
    authorize_url="https://school.example/oauth/authorize",
    token_url="https://school.example/oauth/token",
    userinfo_url="https://school.example/oauth/userinfo",
    scope="openid profile",
    org_code="YANNAN-001",
    org_name="雁南小学实操培训",
    org_id=7,
)
_GXZH_INCOMPLETE = SchoolOAuthSettings(
    slug="gxzh",
    client_id="mg-yannan",
    client_secret="",
    authorize_url="https://school.example/oauth/authorize",
    token_url="https://school.example/oauth/token",
    userinfo_url="https://school.example/oauth/userinfo",
    scope="openid profile",
    org_code="YANNAN-001",
    org_name="雁南小学实操培训",
    org_id=7,
)


def _app() -> FastAPI:
    """Mount only the school SSO routers. This does not start the live server."""
    app = FastAPI()
    app.include_router(portal_router, prefix="/api/auth")
    app.include_router(pages_router)
    return app


@pytest.fixture(name="client")
def fixture_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """TestClient for the school SSO routes."""
    _patch_gxzh_settings(monkeypatch, None)
    monkeypatch.setattr(_PAGES, "consume_school_oauth_state", AsyncMock(return_value=None))
    return TestClient(_app())


def _patch_gxzh_settings(
    monkeypatch: pytest.MonkeyPatch,
    settings: SchoolOAuthSettings | None,
) -> None:
    """Serve one org SSO client without reading the database."""

    async def _resolve(slug: str) -> SchoolOAuthSettings | None:
        if (slug or "").strip().lower() == "gxzh":
            return settings
        return None

    monkeypatch.setattr(_PAGES, "resolve_school_oauth_settings", _resolve)


def test_portal_lists_oauth_and_token_schools(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """校外登录 lists Bayi as a token jump and an enabled org SSO school."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", _WWW)

    async def fake_oauth_schools() -> list[dict[str, object]]:
        return [
            {
                "slug": "gxzh",
                "name": "雁南小学实操培训",
                "name_key": "",
                "ready": True,
            }
        ]

    monkeypatch.setattr(
        "services.auth.school_sso.portal.list_portal_oauth_schools",
        fake_oauth_schools,
    )
    response = client.get("/api/auth/school-sso/schools")
    assert response.status_code == 200
    payload = response.json()
    assert payload["origin"] == _WWW
    rows = {row["slug"]: row for row in payload["schools"]}
    assert rows["bayi"]["login_mode"] == "token"
    assert rows["bayi"]["jump_url"] == f"{_WWW}/sso/bayi?token="
    assert rows["bayi"]["callback_url"] == ""
    assert rows["gxzh"]["login_mode"] == "oauth"
    assert rows["gxzh"]["name"] == "雁南小学实操培训"
    assert rows["gxzh"]["jump_url"] == f"{_WWW}/sso/gxzh"
    assert rows["gxzh"]["callback_url"] == f"{_WWW}/sso/gxzh/callback"
    assert payload["join"]["jump_url_template"] == f"{_WWW}/sso/{{slug}}"
    assert payload["join"]["callback_url_template"] == f"{_WWW}/sso/{{slug}}/callback"


def test_resume_without_cookie_is_unauthenticated(client: TestClient) -> None:
    """A visit with no school resume cookie stays signed out."""
    assert client.get("/api/auth/school-sso/resume").status_code == 405
    response = client.post("/api/auth/school-sso/resume")
    assert response.status_code == 200
    assert response.json() == {"resumed": False, "authenticated": False}


def test_unknown_school_jump_fails(client: TestClient) -> None:
    """An unregistered slug cannot start school login."""
    response = client.get("/sso/nosuch", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=unknown_school" in response.headers["location"]


def test_yannan_start_rejects_when_not_ready(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """雁南小学 stays closed until the OAuth client registration is complete."""
    _patch_gxzh_settings(monkeypatch, _GXZH_INCOMPLETE)
    response = client.get("/sso/gxzh", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=not_ready" in response.headers["location"]


def test_yannan_start_redirects_to_authorize_with_pkce(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A ready school start stores state and redirects with PKCE S256."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", _WWW)
    _patch_gxzh_settings(monkeypatch, _GXZH_SETTINGS)

    async def _mint(settings: SchoolOAuthSettings, code_verifier: str, redirect_uri: str, return_path: str) -> str:
        assert settings.slug == "gxzh"
        assert return_path == "/"
        assert code_verifier
        assert redirect_uri == f"{_WWW}/sso/gxzh/callback"
        return "state-1"

    monkeypatch.setattr(
        "services.auth.school_sso.oauth_flow.mint_school_oauth_state",
        _mint,
    )
    response = client.get("/sso/gxzh", follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    parsed = urlparse(location)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "school.example"
    assert parsed.path == "/oauth/authorize"
    assert query["response_type"] == ["code"]
    assert query["client_id"] == ["mg-yannan"]
    assert query["redirect_uri"] == [f"{_WWW}/sso/gxzh/callback"]
    assert query["state"] == ["state-1"]
    assert query["code_challenge_method"] == ["S256"]
    assert "client_secret" not in query


def test_yannan_jump_is_unknown_school(client: TestClient) -> None:
    """雁南小学 uses gxzh. /sso/yannan is not a login entry."""
    response = client.get("/sso/yannan", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=unknown_school" in response.headers["location"]


def test_yannan_callback_requires_code_and_state(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The callback rejects a redirect that is missing the authorization code."""
    _patch_gxzh_settings(monkeypatch, _GXZH_SETTINGS)
    response = client.get("/sso/gxzh/callback?state=abc", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=missing_code" in response.headers["location"]


def test_yannan_callback_denied_returns_to_login(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A school access_denied callback returns the visitor to the login card."""
    _patch_gxzh_settings(monkeypatch, _GXZH_SETTINGS)
    response = client.get(
        "/sso/gxzh/callback?error=access_denied&state=abc",
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "reason=oauth_denied" in response.headers["location"]


def test_bayi_callback_is_unknown_school(client: TestClient) -> None:
    """Bayi stays a token jump and has no OAuth callback."""
    response = client.get("/sso/bayi/callback?code=x&state=y", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=unknown_school" in response.headers["location"]


def test_bayi_jump_without_token_fails(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Bayi jump with no token cannot open a session."""
    monkeypatch.setattr(_PAGES, "get_school_sso_adapter", lambda slug: replace(BAYI_ADAPTER, ready=lambda: True))
    response = client.get("/sso/bayi", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=missing_token" in response.headers["location"]


def test_login_by_xz_without_token_fails(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Existing 小致 links still require the encrypted jump token."""
    monkeypatch.setattr(_PAGES, "get_school_sso_adapter", lambda slug: replace(BAYI_ADAPTER, ready=lambda: True))
    response = client.get("/loginByXz", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=missing_token" in response.headers["location"]
