"""Dify HTTP redirects keep the Bearer token on same-host hops."""

from __future__ import annotations

from typing import Any, Optional

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from clients.dify import AsyncDifyClient, close_async_dify_shared_sessions
from clients.dify_http_redirect import dify_http_request, dify_redirect_allowed


def test_redirect_allowed_http_to_https_same_host() -> None:
    """TLS upgrade on the same Dify host may keep Authorization."""
    assert dify_redirect_allowed(
        "http://dify.example/v1/conversations",
        "https://dify.example/v1/conversations",
    )


def test_redirect_allowed_rejects_https_downgrade_and_other_host() -> None:
    """Do not follow a TLS downgrade or a hop onto another host."""
    assert not dify_redirect_allowed(
        "https://dify.example/v1/conversations",
        "http://dify.example/v1/conversations",
    )
    assert not dify_redirect_allowed(
        "https://dify.example/v1/conversations",
        "https://evil.example/v1/conversations",
    )


class _StubResponse:
    """Minimal aiohttp response stand-in."""

    def __init__(self, status: int, url: str, headers: dict[str, str], body: bytes) -> None:
        """Store status, URL, headers, and body."""
        self.status = status
        self.url = url
        self.headers = headers
        self._body = body

    async def read(self) -> bytes:
        """Return the stub body."""
        return self._body

    async def json(self) -> Any:
        """Decode the stub JSON body."""
        return {"ok": True}


class _StubRequest:
    """Async context manager for one stubbed request."""

    def __init__(self, response: _StubResponse) -> None:
        """Keep the stub response for the context manager."""
        self._response = response

    async def __aenter__(self) -> _StubResponse:
        """Return the stub response."""
        return self._response

    async def __aexit__(self, *_exc: object) -> None:
        """Close the stub request."""
        return None


class _StubSession:
    """Records each hop and upgrades HTTP conversation URLs to HTTPS."""

    def __init__(self) -> None:
        """Start with an empty hop log."""
        self.calls: list[tuple[str, str, Optional[dict[str, str]]]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> _StubRequest:
        """Record the hop and upgrade HTTP conversation URLs to HTTPS."""
        headers = kwargs.get("headers")
        recorded = dict(headers) if isinstance(headers, dict) else None
        self.calls.append((method, url, recorded))
        if url.startswith("http://"):
            https_url = "https://" + url[len("http://") :]
            return _StubRequest(
                _StubResponse(301, url, {"Location": https_url}, b""),
            )
        return _StubRequest(_StubResponse(200, url, {}, b'{"ok": true}'))


@pytest.mark.asyncio
async def test_http_request_resends_authorization_after_https_upgrade() -> None:
    """A 301 from HTTP to HTTPS must carry the original Bearer token."""
    session = _StubSession()
    headers = {"Authorization": "Bearer slot-2-key"}
    async with dify_http_request(
        session,
        "GET",
        "http://dify.example/v1/conversations",
        headers=headers,
        params={"user": "prod_mg_user_3", "limit": 1},
    ) as response:
        assert response.status == 200
    assert len(session.calls) == 2
    assert session.calls[0][1].startswith("http://")
    assert session.calls[1][1].startswith("https://")
    assert session.calls[1][2] == headers


@pytest.mark.asyncio
async def test_cross_host_redirect_is_not_followed() -> None:
    """A hop to another host stays on the 301 so the API key is not leaked."""

    class _CrossHostSession(_StubSession):
        def request(self, method: str, url: str, **kwargs: Any) -> _StubRequest:
            """Record the hop and redirect onto another host."""
            headers = kwargs.get("headers")
            recorded = dict(headers) if isinstance(headers, dict) else None
            self.calls.append((method, url, recorded))
            return _StubRequest(
                _StubResponse(301, url, {"Location": "https://evil.example/steal"}, b""),
            )

    session = _CrossHostSession()
    async with dify_http_request(
        session,
        "GET",
        "https://dify.example/v1/conversations",
        headers={"Authorization": "Bearer slot-2-key"},
    ) as response:
        assert response.status == 301
    assert len(session.calls) == 1


@pytest.mark.asyncio
async def test_lan_http_without_redirect_keeps_bearer_and_scheme() -> None:
    """Same-host LAN HTTP stays HTTP and still sends the Bearer token."""
    seen: dict[str, str] = {}

    async def conversations(request: web.Request) -> web.StreamResponse:
        seen["authorization"] = request.headers.get("Authorization", "")
        seen["scheme"] = request.scheme
        seen["path"] = request.path
        return web.json_response({"data": [], "has_more": False, "limit": 1})

    app = web.Application()
    app.router.add_get("/v1/conversations", conversations)
    server = TestServer(app)
    await server.start_server()
    try:
        client = AsyncDifyClient(
            api_key="lan-main-key",
            api_url=str(server.make_url("/v1")),
            timeout=10,
        )
        result = await client.get_conversations(user_id="prod_mg_user_3", limit=1)
        assert result["data"] == []
        assert seen["authorization"] == "Bearer lan-main-key"
        assert seen["scheme"] == "http"
        assert seen["path"] == "/v1/conversations"
        assert client.api_url.startswith("http://")
    finally:
        await server.close()
        await close_async_dify_shared_sessions()


@pytest.mark.asyncio
async def test_async_dify_client_keeps_bearer_across_local_redirect() -> None:
    """Conversation list follows a same-host redirect and still authenticates."""
    seen: dict[str, str] = {}

    async def conversations(request: web.Request) -> web.StreamResponse:
        if request.path.endswith("/conversations"):
            raise web.HTTPFound(location="/v1/conversations-ok")
        seen["authorization"] = request.headers.get("Authorization", "")
        return web.json_response({"data": [], "has_more": False, "limit": 1})

    app = web.Application()
    app.router.add_get("/v1/conversations", conversations)
    app.router.add_get("/v1/conversations-ok", conversations)
    server = TestServer(app)
    await server.start_server()
    try:
        client = AsyncDifyClient(
            api_key="slot-2-key",
            api_url=str(server.make_url("/v1")),
            timeout=10,
        )
        result = await client.get_conversations(user_id="prod_mg_user_3", limit=1)
        assert result["data"] == []
        assert seen["authorization"] == "Bearer slot-2-key"
    finally:
        await server.close()
        await close_async_dify_shared_sessions()
