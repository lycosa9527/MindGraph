"""Mimic a school OAuth round trip against a local fake IdP."""

from __future__ import annotations

import socket
import sys
import threading
import time
from collections.abc import Iterator
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

import pytest
import uvicorn
from fastapi import FastAPI, Request as FastAPIRequest
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.testclient import TestClient

from routers.auth.school_sso import router as portal_router
from routers.core.school_sso_pages import router as pages_router
from services.auth.school_sso.oauth_config import SchoolOAuthSettings
from services.auth.school_sso.oauth_pkce import code_challenge_s256
from services.auth.school_sso.types import SchoolSsoProfile

_PAGES = sys.modules["routers.core.school_sso_pages"]
_ORIGIN = "http://localhost:9527"
_CLIENT_ID = "mg-yannan"
_CLIENT_SECRET = "school-secret"
_REDIRECT = f"{_ORIGIN}/sso/gxzh/callback"  # gxzh is 雁南小学 (yannan)


class _FakeRedis:
    """In-memory Redis stand-in for one-time OAuth state."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def set(self, key: str, value: str, ex: int | None = None, nx: bool = False) -> bool:
        """Store a value. ``ex`` is accepted to match the real client."""
        del ex
        if nx and key in self.store:
            return False
        self.store[key] = value
        return True

    async def eval(self, script: str, nkeys: int, key: str) -> str | bool:
        """Consume a key once, matching the school OAuth Lua helper."""
        del script, nkeys
        value = self.store.pop(key, None)
        if value is None:
            return False
        return value


def _free_port() -> int:
    """Return an unused localhost TCP port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class _FakeSchoolIdp:
    """Tiny authorization server: authorize, token, and userinfo."""

    def __init__(self) -> None:
        self.codes: dict[str, dict[str, str]] = {}
        self.tokens: dict[str, str] = {}
        self.port = _free_port()
        self.server = uvicorn.Server(
            uvicorn.Config(
                self._build_app(),
                host="127.0.0.1",
                port=self.port,
                log_level="error",
            )
        )
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def origin(self) -> str:
        """Return the fake IdP origin."""
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        """Serve the fake school endpoints."""
        self.thread.start()
        deadline = time.time() + 5
        while time.time() < deadline:
            if self.server.started:
                return
            time.sleep(0.02)
        raise RuntimeError("fake school IdP did not start")

    def stop(self) -> None:
        """Stop the fake school endpoints."""
        self.server.should_exit = True
        self.thread.join(timeout=2)

    def _build_app(self) -> FastAPI:
        """Create the authorize, token, and userinfo routes."""
        app = FastAPI()
        idp = self

        @app.get("/oauth/authorize")
        async def authorize(request: FastAPIRequest):
            query = request.query_params
            redirect_uri = query.get("redirect_uri", "")
            state = query.get("state", "")
            challenge = query.get("code_challenge", "")
            if (
                query.get("client_id") != _CLIENT_ID
                or redirect_uri != _REDIRECT
                or query.get("code_challenge_method") != "S256"
                or query.get("response_type") != "code"
                or not state
                or not challenge
            ):
                return JSONResponse({"error": "invalid_request"}, status_code=400)
            code = f"code-{len(idp.codes) + 1}"
            idp.codes[code] = {
                "challenge": challenge,
                "redirect_uri": redirect_uri,
                "state": state,
            }
            return RedirectResponse(url=f"{redirect_uri}?code={code}&state={state}", status_code=302)

        @app.post("/oauth/token")
        async def token(request: FastAPIRequest):
            form = await request.form()
            code = str(form.get("code") or "")
            stored = idp.codes.pop(code, None)
            verifier = str(form.get("code_verifier") or "")
            if (
                stored is None
                or str(form.get("grant_type") or "") != "authorization_code"
                or str(form.get("client_id") or "") != _CLIENT_ID
                or str(form.get("client_secret") or "") != _CLIENT_SECRET
                or str(form.get("redirect_uri") or "") != stored["redirect_uri"]
                or code_challenge_s256(verifier) != stored["challenge"]
            ):
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            access_token = f"tok-{code}"
            idp.tokens[access_token] = "yn-42"
            return {"access_token": access_token, "token_type": "Bearer", "expires_in": 300}

        @app.get("/oauth/userinfo")
        async def userinfo(request: FastAPIRequest):
            header = request.headers.get("Authorization", "")
            access_token = header.removeprefix("Bearer ").strip()
            if access_token not in idp.tokens:
                return JSONResponse({"error": "invalid_token"}, status_code=401)
            return {"sub": "yn-42", "name": "Li Teacher", "nickname": "Li"}

        return app


def _app() -> FastAPI:
    """Mount only the school SSO routers."""
    app = FastAPI()
    app.include_router(portal_router, prefix="/api/auth")
    app.include_router(pages_router)
    return app


@pytest.fixture(name="idp")
def fixture_idp() -> Iterator[_FakeSchoolIdp]:
    """Start and stop the fake school IdP."""
    server = _FakeSchoolIdp()
    server.start()
    try:
        yield server
    finally:
        server.stop()


@pytest.fixture(name="client")
def fixture_client(
    monkeypatch: pytest.MonkeyPatch,
    idp: _FakeSchoolIdp,
) -> Iterator[TestClient]:
    """Ready 雁南小学 against the fake IdP, with Redis and login stubbed."""
    redis = _FakeRedis()
    monkeypatch.setenv("EXTERNAL_BASE_URL", _ORIGIN)
    settings = SchoolOAuthSettings(
        slug="gxzh",
        client_id=_CLIENT_ID,
        client_secret=_CLIENT_SECRET,
        authorize_url=f"{idp.origin}/oauth/authorize",
        token_url=f"{idp.origin}/oauth/token",
        userinfo_url=f"{idp.origin}/oauth/userinfo",
        scope="openid profile",
        org_code="YANNAN-001",
        org_name="雁南小学实操培训",
        org_id=7,
    )

    async def _resolve(slug: str) -> SchoolOAuthSettings | None:
        if (slug or "").strip().lower() == "gxzh":
            return settings
        return None

    monkeypatch.setattr(_PAGES, "resolve_school_oauth_settings", _resolve)
    monkeypatch.setattr(
        "services.auth.school_sso.oauth_state.get_async_redis",
        lambda: redis,
    )

    async def _login(response: object, request: object, profile: SchoolSsoProfile) -> SimpleNamespace:
        del response, request, profile
        return SimpleNamespace(id=42)

    monkeypatch.setattr(_PAGES, "login_with_school_profile", _login)
    yield TestClient(_app())


class _NoRedirect(HTTPRedirectHandler):
    """Keep the school 302 so the test can hand the callback to MindGraph."""

    def redirect_request(
        self,
        req: Request,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        """Refuse to follow the callback redirect."""
        del req, fp, code, msg, headers, newurl


def _authorize_and_callback_query(start_location: str) -> str:
    """Ask the fake school to authorize, then return the callback query."""
    opener = build_opener(_NoRedirect)
    request = Request(start_location, method="GET")
    location = ""
    try:
        opener.open(request, timeout=5)
        raise AssertionError("school authorize must redirect back to MindGraph")
    except HTTPError as exc:
        if exc.code not in {301, 302, 303, 307, 308}:
            raise
        location = exc.headers.get("Location", "")
    parsed = urlparse(location)
    assert parsed.path == "/sso/gxzh/callback"
    return parsed.query


def test_oauth_round_trip_reaches_school_profile(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Start, authorize, callback, token, and userinfo produce one school profile."""
    seen: dict[str, SchoolSsoProfile] = {}

    async def _login(response: object, request: object, profile: SchoolSsoProfile) -> SimpleNamespace:
        del response, request
        seen["profile"] = profile
        return SimpleNamespace(id=42)

    monkeypatch.setattr(_PAGES, "login_with_school_profile", _login)
    destination = "/mindgraph?diagram=42#node"
    start = client.get("/sso/gxzh", params={"redirect": destination}, follow_redirects=False)
    assert start.status_code == 303
    authorize_url = start.headers["location"]
    parsed = urlparse(authorize_url)
    query = parse_qs(parsed.query)
    assert parsed.path == "/oauth/authorize"
    assert query["code_challenge_method"] == ["S256"]
    assert "client_secret" not in query
    assert "redirect" not in query

    callback_query = _authorize_and_callback_query(authorize_url)
    callback = client.get(f"/sso/gxzh/callback?{callback_query}", follow_redirects=False)
    assert callback.status_code == 303
    assert callback.headers["location"] == destination
    profile = seen["profile"]
    assert profile.school == "gxzh"
    assert profile.subject == "yn-42"
    assert profile.display_name == "Li Teacher"


@pytest.mark.parametrize("destination", ["//other.example", "https://other.example", "/\\other.example"])
def test_oauth_round_trip_only_returns_to_local_paths(client: TestClient, destination: str) -> None:
    """The registered callback is constant and a nonlocal destination falls back to home."""
    start = client.get("/sso/gxzh", params={"redirect": destination}, follow_redirects=False)
    query = _authorize_and_callback_query(start.headers["location"])
    callback = client.get(f"/sso/gxzh/callback?{query}", follow_redirects=False)
    assert callback.headers["location"] == "/"


def test_oauth_denial_preserves_destination_for_retry(client: TestClient) -> None:
    """A denial consumes the pending request and keeps the teacher on the sign-in page."""
    start = client.get("/sso/gxzh", params={"redirect": "/mindgraph?diagram=42"}, follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    denied = client.get("/sso/gxzh/callback", params={"state": state, "error": "access_denied"}, follow_redirects=False)
    query = parse_qs(urlparse(denied.headers["location"]).query)
    assert query["redirect"] == ["/mindgraph?diagram=42"]
    assert query["school_sso"] == ["failed"]
    retry = client.get("/sso/gxzh/callback", params={"state": state, "code": "unused"}, follow_redirects=False)
    assert "reason=invalid_token" in retry.headers["location"]


def test_oauth_round_trip_rejects_replayed_state(client: TestClient) -> None:
    """A callback state can be consumed only once."""
    start = client.get("/sso/gxzh", follow_redirects=False)
    callback_query = _authorize_and_callback_query(start.headers["location"])
    first = client.get(f"/sso/gxzh/callback?{callback_query}", follow_redirects=False)
    assert first.status_code == 303
    assert first.headers["location"] == "/"
    second = client.get(f"/sso/gxzh/callback?{callback_query}", follow_redirects=False)
    assert second.status_code == 303
    assert "reason=invalid_token" in second.headers["location"]
