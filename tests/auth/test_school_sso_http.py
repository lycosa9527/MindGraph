"""In-process HTTP smoke for school SSO portal and jump routes."""

from __future__ import annotations

import sys
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers.auth.school_sso import router as portal_router
from routers.core.school_sso_pages import router as pages_router

_PAGES = sys.modules["routers.core.school_sso_pages"]

_WWW = "https://www.mindspringedu.com"
_YANNAN_ENV = (
    "YANNAN_OAUTH_CLIENT_ID",
    "YANNAN_OAUTH_CLIENT_SECRET",
    "YANNAN_OAUTH_AUTHORIZE_URL",
    "YANNAN_OAUTH_TOKEN_URL",
    "YANNAN_OAUTH_USERINFO_URL",
)


def _app() -> FastAPI:
    """Mount only the school SSO routers. This does not start the live server."""
    app = FastAPI()
    app.include_router(portal_router, prefix="/api/auth")
    app.include_router(pages_router)
    return app


@pytest.fixture(name="client")
def fixture_client() -> TestClient:
    """TestClient for the school SSO routes."""
    return TestClient(_app())


def _clear_yannan_oauth(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave 雁南小学 unconfigured for this test."""
    for name in _YANNAN_ENV:
        monkeypatch.delenv(name, raising=False)


def _enable_yannan_oauth(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fill a complete 雁南小学 OAuth client registration."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", _WWW)
    monkeypatch.setenv("YANNAN_OAUTH_CLIENT_ID", "mg-yannan")
    monkeypatch.setenv("YANNAN_OAUTH_CLIENT_SECRET", "school-secret")
    monkeypatch.setenv("YANNAN_OAUTH_AUTHORIZE_URL", "https://school.example/oauth/authorize")
    monkeypatch.setenv("YANNAN_OAUTH_TOKEN_URL", "https://school.example/oauth/token")
    monkeypatch.setenv("YANNAN_OAUTH_USERINFO_URL", "https://school.example/oauth/userinfo")


def test_portal_lists_oauth_and_token_schools(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """校外登录 lists Bayi as a token jump and 雁南小学 as OAuth start + callback."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", _WWW)
    response = client.get("/api/auth/school-sso/schools")
    assert response.status_code == 200
    payload = response.json()
    assert payload["origin"] == _WWW
    rows = {row["slug"]: row for row in payload["schools"]}
    assert rows["bayi"]["login_mode"] == "token"
    assert rows["bayi"]["jump_url"] == f"{_WWW}/sso/bayi?token="
    assert rows["bayi"]["callback_url"] == ""
    assert rows["yannan"]["login_mode"] == "oauth"
    assert rows["yannan"]["jump_url"] == f"{_WWW}/sso/yannan"
    assert rows["yannan"]["callback_url"] == f"{_WWW}/sso/yannan/callback"
    assert payload["join"]["jump_url_template"] == f"{_WWW}/sso/{{slug}}"
    assert payload["join"]["callback_url_template"] == f"{_WWW}/sso/{{slug}}/callback"


def test_resume_without_cookie_is_unauthenticated(client: TestClient) -> None:
    """A visit with no school resume cookie stays signed out."""
    response = client.get("/api/auth/school-sso/resume")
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
    _clear_yannan_oauth(monkeypatch)
    response = client.get("/sso/yannan", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=not_ready" in response.headers["location"]


def test_yannan_start_redirects_to_authorize_with_pkce(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A ready school start stores state and redirects with PKCE S256."""
    _enable_yannan_oauth(monkeypatch)

    async def _mint(school: str, code_verifier: str, redirect_uri: str) -> str:
        assert school == "yannan"
        assert code_verifier
        assert redirect_uri == f"{_WWW}/sso/yannan/callback"
        return "state-1"

    monkeypatch.setattr(
        "services.auth.school_sso.oauth_flow.mint_school_oauth_state",
        _mint,
    )
    response = client.get("/sso/yannan", follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    parsed = urlparse(location)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "school.example"
    assert parsed.path == "/oauth/authorize"
    assert query["response_type"] == ["code"]
    assert query["client_id"] == ["mg-yannan"]
    assert query["redirect_uri"] == [f"{_WWW}/sso/yannan/callback"]
    assert query["state"] == ["state-1"]
    assert query["code_challenge_method"] == ["S256"]
    assert "client_secret" not in query


def test_yannan_callback_requires_code_and_state(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The callback rejects a redirect that is missing the authorization code."""
    _enable_yannan_oauth(monkeypatch)
    response = client.get("/sso/yannan/callback?state=abc", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=missing_code" in response.headers["location"]


def test_yannan_callback_denied_returns_to_login(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A school access_denied callback returns the visitor to the login card."""
    _enable_yannan_oauth(monkeypatch)
    response = client.get(
        "/sso/yannan/callback?error=access_denied&state=abc",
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
    monkeypatch.setattr(_PAGES, "school_adapter_ready", lambda slug: slug == "bayi")
    response = client.get("/sso/bayi", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=missing_token" in response.headers["location"]


def test_login_by_xz_without_token_fails(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Existing 小致 links still require the encrypted jump token."""
    monkeypatch.setattr(_PAGES, "school_adapter_ready", lambda slug: slug == "bayi")
    response = client.get("/loginByXz", follow_redirects=False)
    assert response.status_code == 303
    assert "reason=missing_token" in response.headers["location"]
