"""School SSO usage lock helpers."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from starlette.requests import Request as StarletteRequest
from starlette.responses import Response

from models.domain.auth import Organization
from routers.auth.org_profile import organization_session_payload
from services.infrastructure.http.sso_lock_middleware import school_sso_lock_middleware
from utils.auth.auth_resolution import AUTH_CONTEXT_USER_ATTR, resolve_authenticated_user_optional
from utils.auth.org_sso_lock import (
    ORG_SSO_LOCKED_CODE,
    is_org_sso_locked,
    is_org_sso_locked_http_exception,
    org_sso_locked_detail,
    raise_if_org_sso_locked,
    raise_if_request_org_sso_locked,
    should_bypass_org_sso_lock,
    sso_lock_allows_path,
    user_blocked_by_org_sso_lock,
)
from utils.auth.org_subscription import enforce_org_accessible_or_raise


def test_locked_school_member_is_blocked() -> None:
    """Teachers in a locked school cannot use the platform."""
    user = SimpleNamespace(role="teacher")
    org = SimpleNamespace(sso_locked=True)
    assert is_org_sso_locked(org) is True
    assert user_blocked_by_org_sso_lock(user, org) is True


def test_platform_admin_bypasses_sso_lock() -> None:
    """Platform admins can still open a locked school."""
    user = SimpleNamespace(role="superadmin")
    org = SimpleNamespace(sso_locked=True)
    assert should_bypass_org_sso_lock(user) is True
    assert user_blocked_by_org_sso_lock(user, org) is False


def test_bootstrap_paths_stay_open() -> None:
    """Login bootstrap and the SPA shell stay reachable while locked."""
    assert sso_lock_allows_path("/api/auth/me") is True
    assert sso_lock_allows_path("/api/auth/logout") is True
    assert sso_lock_allows_path("/api/auth/refresh") is True
    assert sso_lock_allows_path("/mindgraph") is True
    assert sso_lock_allows_path("/api/auth/session-status") is True
    assert sso_lock_allows_path("/api/diagrams") is False
    assert sso_lock_allows_path("/c/abcdEFGH12345678") is False
    assert sso_lock_allows_path("") is False


def test_lock_detail_uses_stable_code() -> None:
    """The 403 body carries the frontend lock code."""
    detail = org_sso_locked_detail("zh")
    assert detail["code"] == ORG_SSO_LOCKED_CODE
    assert "解锁" in detail["message"]


@pytest.mark.asyncio
async def test_raise_if_locked_member() -> None:
    """A locked teacher gets a structured 403."""
    user = SimpleNamespace(role="teacher")
    org = SimpleNamespace(sso_locked=True)
    with pytest.raises(HTTPException) as exc_info:
        await raise_if_org_sso_locked(user, org, "en")
    assert exc_info.value.status_code == 403
    detail = exc_info.value.detail
    assert isinstance(detail, dict)
    assert detail.get("code") == ORG_SSO_LOCKED_CODE


@pytest.mark.asyncio
async def test_request_lock_allows_me_and_blocks_product_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """JWT handlers keep /me open and reject other product APIs while locked."""
    user = SimpleNamespace(role="teacher", organization_id=7)
    org = SimpleNamespace(sso_locked=True)
    monkeypatch.setattr(
        "utils.auth.org_sso_lock.load_user_org",
        AsyncMock(return_value=org),
    )
    me = SimpleNamespace(url=SimpleNamespace(path="/api/auth/me"), headers={})
    await raise_if_request_org_sso_locked(user, me, "en")
    blocked = SimpleNamespace(url=SimpleNamespace(path="/api/diagrams"), headers={})
    with pytest.raises(HTTPException) as exc_info:
        await raise_if_request_org_sso_locked(user, blocked, "en")
    assert exc_info.value.status_code == 403
    detail = exc_info.value.detail
    assert isinstance(detail, dict)
    assert detail.get("code") == ORG_SSO_LOCKED_CODE


@pytest.mark.asyncio
async def test_login_gate_ignores_sso_lock() -> None:
    """SSO lock does not run at login. An active school still issues a session."""
    org = Organization(
        id=7,
        code="YN-001",
        name="雁南小学",
        is_active=True,
        sso_locked=True,
        school_tier="standard",
    )
    user = SimpleNamespace(role="teacher")
    result = await enforce_org_accessible_or_raise(org, "en", user)
    assert result is org


def test_session_payload_exposes_sso_lock() -> None:
    """Login and /me tell the client the school is locked."""
    org = Organization(
        id=7,
        code="YN-001",
        name="雁南小学",
        display_name="雁南小学",
        sso_locked=True,
        school_tier="standard",
    )
    payload = organization_session_payload(org, custom_llm={})
    assert payload["sso_locked"] is True


def _locked_client(user: SimpleNamespace) -> TestClient:
    """HTTP app that runs the SSO lock after a signed-in user is attached."""
    app = FastAPI()

    @app.get("/api/diagrams")
    async def diagrams() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/api/auth/me")
    async def me() -> dict[str, bool]:
        return {"ok": True}

    app.middleware("http")(school_sso_lock_middleware)

    @app.middleware("http")
    async def attach_user(request: Request, call_next) -> Response:
        setattr(request.state, AUTH_CONTEXT_USER_ATTR, user)
        return await call_next(request)

    return TestClient(app)


def test_locked_member_product_api_returns_lock_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """A locked teacher can open /me, and product APIs return organization_sso_locked."""
    user = SimpleNamespace(role="teacher", organization_id=7)
    org = SimpleNamespace(sso_locked=True)
    monkeypatch.setattr(
        "services.infrastructure.http.sso_lock_middleware.load_user_org",
        AsyncMock(return_value=org),
    )
    client = _locked_client(user)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    blocked = client.get("/api/diagrams")
    assert blocked.status_code == 403
    detail = blocked.json()["detail"]
    assert detail["code"] == ORG_SSO_LOCKED_CODE


def test_platform_admin_bypasses_locked_product_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """Platform admins can still call product APIs for a locked school."""
    user = SimpleNamespace(role="superadmin", organization_id=7)
    org = SimpleNamespace(sso_locked=True)
    monkeypatch.setattr(
        "services.infrastructure.http.sso_lock_middleware.load_user_org",
        AsyncMock(return_value=org),
    )
    client = _locked_client(user)
    response = client.get("/api/diagrams")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


@pytest.mark.asyncio
async def test_optional_mgat_lock_is_not_treated_as_anonymous(monkeypatch: pytest.MonkeyPatch) -> None:
    """A locked mgat_ caller stays a 403, so middleware cannot treat them as signed out."""
    request = StarletteRequest(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/diagrams",
            "raw_path": b"/api/diagrams",
            "query_string": b"",
            "headers": [(b"x-mg-account", b"13800000000")],
            "client": ("127.0.0.1", 123),
            "server": ("test", 80),
        }
    )

    async def _locked_token(*_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=403, detail=org_sso_locked_detail("en"))

    monkeypatch.setattr(
        "utils.auth.auth_resolution.extract_bearer_token",
        lambda _request: "mgat_test",
    )
    monkeypatch.setattr("utils.auth.auth_resolution.validate_user_token", _locked_token)
    with pytest.raises(HTTPException) as exc_info:
        await resolve_authenticated_user_optional(request)
    assert is_org_sso_locked_http_exception(exc_info.value)
