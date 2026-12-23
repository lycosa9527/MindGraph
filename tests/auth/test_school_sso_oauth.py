"""OAuth 2.0 authorization-code helpers for school SSO."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest

from services.auth.school_sso.oauth_client import exchange_authorization_code, fetch_oauth_userinfo
from services.auth.school_sso.oauth_config import SchoolOAuthSettings, school_oauth_settings
from services.auth.school_sso.oauth_pkce import (
    build_authorize_url,
    code_challenge_s256,
    oauth_redirect_uri,
)
from services.auth.school_sso.oauth_profile import profile_from_userinfo

_SETTINGS = SchoolOAuthSettings(
    slug="yannan",
    client_id="mg-yannan",
    client_secret="school-secret",
    authorize_url="https://school.example/oauth/authorize",
    token_url="https://school.example/oauth/token",
    userinfo_url="https://school.example/oauth/userinfo",
    scope="openid profile",
    org_code="YANNAN-001",
    org_name="雁南小学",
)


def test_pkce_s256_matches_rfc7636_appendix_b() -> None:
    """The S256 challenge matches the RFC 7636 example."""
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert code_challenge_s256(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_authorize_url_uses_code_pkce_and_state() -> None:
    """The authorize request is authorization code with state and PKCE S256."""
    redirect_uri = oauth_redirect_uri("https://www.mindspringedu.com", "yannan")
    assert redirect_uri == "https://www.mindspringedu.com/sso/yannan/callback"
    url = build_authorize_url(
        _SETTINGS,
        redirect_uri=redirect_uri,
        state="state-1",
        code_verifier="dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk",
    )
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "school.example"
    assert parsed.path == "/oauth/authorize"
    assert query["response_type"] == ["code"]
    assert query["client_id"] == ["mg-yannan"]
    assert query["redirect_uri"] == [redirect_uri]
    assert query["scope"] == ["openid profile"]
    assert query["state"] == ["state-1"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["code_challenge"] == ["E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"]
    assert "client_secret" not in query


def test_userinfo_reads_oidc_sub_and_name() -> None:
    """OpenID Connect userinfo uses sub as the stable school subject."""
    profile = profile_from_userinfo(_SETTINGS, {"sub": "yn-42", "name": "李老师"})
    assert profile is not None
    assert profile.subject == "yn-42"
    assert profile.display_name == "李老师"
    assert profile.school == "yannan"


def test_userinfo_requires_a_stable_subject() -> None:
    """A userinfo document without sub or a school user id cannot open an account."""
    assert profile_from_userinfo(_SETTINGS, {"name": "李老师"}) is None


def test_userinfo_prefers_name_over_nickname() -> None:
    """Display name is one field. When both exist, name wins over nickname."""
    profile = profile_from_userinfo(
        _SETTINGS,
        {"sub": "yn-42", "name": "李老师", "nickname": "小李"},
    )
    assert profile is not None
    assert profile.display_name == "李老师"


def test_school_oauth_settings_load_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """A registered OAuth school reads its client from the matching env prefix."""
    monkeypatch.setenv("YANNAN_OAUTH_CLIENT_ID", "mg-yannan")
    monkeypatch.setenv("YANNAN_OAUTH_CLIENT_SECRET", "school-secret")
    monkeypatch.setenv("YANNAN_OAUTH_AUTHORIZE_URL", "https://school.example/oauth/authorize")
    monkeypatch.setenv("YANNAN_OAUTH_TOKEN_URL", "https://school.example/oauth/token")
    monkeypatch.setenv("YANNAN_OAUTH_USERINFO_URL", "https://school.example/oauth/userinfo")
    settings = school_oauth_settings("yannan")
    assert settings is not None
    assert settings.client_id == "mg-yannan"
    assert settings.authorize_url == "https://school.example/oauth/authorize"
    assert school_oauth_settings("bayi") is None


def _async_client(response: MagicMock) -> AsyncMock:
    """Return an httpx2 AsyncClient stand-in that yields one response."""
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.get = AsyncMock(return_value=response)
    client.__aenter__.return_value = client
    client.__aexit__.return_value = False
    return client


@pytest.mark.asyncio
async def test_token_exchange_posts_form_and_reads_access_token() -> None:
    """The token request is form-urlencoded and returns the access token."""
    payload = MagicMock()
    payload.raise_for_status = MagicMock()
    payload.json = MagicMock(return_value={"access_token": "tok-1", "token_type": "Bearer"})
    client = _async_client(payload)
    with patch("services.auth.school_sso.oauth_client.httpx2.AsyncClient", return_value=client):
        token = await exchange_authorization_code(
            _SETTINGS,
            code="code-1",
            redirect_uri="https://www.mindspringedu.com/sso/yannan/callback",
            code_verifier="verifier-1",
        )
    assert token == "tok-1"
    client.post.assert_awaited_once()
    kwargs = client.post.await_args.kwargs
    assert kwargs["data"]["grant_type"] == "authorization_code"
    assert kwargs["data"]["code"] == "code-1"
    assert kwargs["data"]["client_secret"] == "school-secret"
    assert kwargs["data"]["code_verifier"] == "verifier-1"


@pytest.mark.asyncio
async def test_userinfo_get_sends_bearer_token() -> None:
    """Userinfo is a GET with Authorization Bearer."""
    payload = MagicMock()
    payload.raise_for_status = MagicMock()
    payload.json = MagicMock(return_value={"sub": "yn-42", "name": "李老师"})
    client = _async_client(payload)
    with patch("services.auth.school_sso.oauth_client.httpx2.AsyncClient", return_value=client):
        document = await fetch_oauth_userinfo(_SETTINGS, "tok-1")
    assert document == {"sub": "yn-42", "name": "李老师"}
    client.get.assert_awaited_once()
    kwargs = client.get.await_args.kwargs
    assert kwargs["headers"]["Authorization"] == "Bearer tok-1"
