"""Dify HTTP redirects keep the Bearer token on same-host hops."""

from __future__ import annotations

import asyncio
from contextlib import aclosing
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from clients.dify import AsyncDifyClient, close_async_dify_shared_sessions
from clients.dify_exceptions import DifyAPIError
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


def _request_context(status: int, url: str, location: str = "") -> MagicMock:
    """Model one aiohttp request and track its response lifetime."""
    context = MagicMock()
    response = MagicMock(spec=aiohttp.ClientResponse)
    response.status = status
    response.url = url
    response.headers = {"Location": location} if location else {}
    context.__aenter__.return_value = response
    return context


@pytest.mark.asyncio
async def test_conversation_connection_failure_preserves_cause(monkeypatch: pytest.MonkeyPatch) -> None:
    """A real aiohttp request failing before entry must reach Dify outage handling."""
    error = aiohttp.ClientConnectionError("connection failed")
    monkeypatch.setattr(aiohttp.TCPConnector, "connect", AsyncMock(side_effect=error))
    client = AsyncDifyClient(api_key="test", api_url="https://dify.invalid/v1")
    try:
        with pytest.raises(DifyAPIError) as caught:
            await client.get_conversations(user_id="prod_mg_user_3")
        api_error = caught.value
        assert api_error.status_code == 502
        assert api_error.__cause__ is error
    finally:
        await close_async_dify_shared_sessions()


@pytest.mark.asyncio
async def test_stream_close_releases_final_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """A consumer stopping after one event releases both sides of the redirect."""
    base = "https://dify.invalid/v1"
    first = _request_context(307, f"{base}/chat-messages", "/v1/stream")
    final = _request_context(200, f"{base}/stream")
    chunks = final.__aenter__.return_value.content.iter_chunked.return_value
    chunks.__aiter__.return_value = [b'data: {"event":"message"}\n', b"data: [DONE]\n"]
    monkeypatch.setattr(aiohttp.ClientSession, "request", MagicMock(side_effect=[first, final]))
    client = AsyncDifyClient(api_key="test", api_url=base)
    try:
        async with aclosing(client.stream_chat("Hello", "user")) as stream:
            assert (await anext(stream))["event"] == "message"
            first.__aexit__.assert_awaited_once()
            final.__aexit__.assert_not_awaited()
        final.__aexit__.assert_awaited_once()
    finally:
        await close_async_dify_shared_sessions()


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [TimeoutError(), asyncio.CancelledError()])
async def test_failed_redirect_entry_only_closes_previous_hop(error: BaseException) -> None:
    """Never exit a failed request or mask its timeout or cancellation."""
    url = "https://dify.example/v1/conversations"
    first = _request_context(307, url, "/v1/next")
    failed = MagicMock()
    failed.__aenter__.side_effect = error
    session = MagicMock(spec=aiohttp.ClientSession)
    session.request.side_effect = [first, failed]
    with pytest.raises(type(error)) as caught:
        async with dify_http_request(session, "GET", url):
            pytest.fail("unexpected response")
    assert caught.value is error
    first.__aexit__.assert_awaited_once()
    failed.__aexit__.assert_not_awaited()


@pytest.mark.asyncio
async def test_http_request_resends_authorization_after_https_upgrade() -> None:
    """A 301 from HTTP to HTTPS must carry the original Bearer token."""
    url = "http://dify.example/v1/conversations"
    location = "https://dify.example/v1/conversations"
    query = "?user=prod_mg_user_3&limit=1"
    target = location + query
    first = _request_context(301, url + query, location)
    final = _request_context(200, target)
    session = MagicMock(spec=aiohttp.ClientSession)
    session.request.side_effect = [first, final]
    headers = {"Authorization": "Bearer slot-2-key"}
    async with dify_http_request(
        session,
        "GET",
        url,
        headers=headers,
        params={"user": "prod_mg_user_3", "limit": 1},
    ) as response:
        assert response.status == 200
        first.__aexit__.assert_awaited_once()
        final.__aexit__.assert_not_awaited()
    final.__aexit__.assert_awaited_once()
    session.request.assert_called_with("GET", target, headers=headers, allow_redirects=False)


@pytest.mark.asyncio
async def test_post_redirect_drops_body_without_mutating_headers() -> None:
    """A same-scheme 302 becomes GET with no body or caller header changes."""
    url = "https://dify.example/v1/chat-messages"
    target = "https://dify.example/v1/result"
    headers = {"Authorization": "Bearer test", "Content-Type": "application/json"}
    session = MagicMock(spec=aiohttp.ClientSession)
    session.request.side_effect = [_request_context(302, url, target), _request_context(200, target)]
    async with dify_http_request(session, "POST", url, headers=headers, json={"query": "test"}):
        session.request.assert_called_with(
            "GET", target, headers={"Authorization": "Bearer test"}, allow_redirects=False
        )
    assert headers["Content-Type"] == "application/json"


@pytest.mark.asyncio
async def test_cross_host_redirect_is_not_followed() -> None:
    """A hop to another host stays on the 301 so the API key is not leaked."""

    url = "https://dify.example/v1/conversations"
    session = MagicMock(spec=aiohttp.ClientSession)
    session.request.return_value = _request_context(301, url, "https://evil.example/steal")
    async with dify_http_request(
        session,
        "GET",
        url,
        headers={"Authorization": "Bearer slot-2-key"},
    ) as response:
        assert response.status == 301
    session.request.assert_called_once()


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
