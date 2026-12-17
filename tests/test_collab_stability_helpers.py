"""Unit tests for canvas-collab stability helpers."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from starlette.datastructures import Headers

from services.online_collab.lifecycle import online_collab_session_closing as sc
from utils.collab_ws_origin import (
    canvas_collab_websocket_origin_is_allowed,
    close_ws_if_origin_disallowed,
    load_collab_ws_allowed_origins_env,
    parse_collab_ws_allowed_origins,
)


class _OriginSocket:
    """Minimal socket for the production CSWSH close path."""

    def __init__(self, origin: str, host: str = "") -> None:
        """Store the Origin and Host headers the browser sent."""
        pairs = {"origin": origin}
        if host:
            pairs["host"] = host
        self.headers = Headers(pairs)
        self.closed: list[tuple[int, str]] = []

    async def close(self, code: int = 1000, reason: str = "") -> None:
        """Record a close so the test can see a rejection."""
        self.closed.append((code, reason))


def test_parse_collab_ws_allowed_origins_trims_and_lowercases_scheme_host() -> None:
    """Test parse collab ws allowed origins trims and lowercases scheme host."""
    got = parse_collab_ws_allowed_origins(
        " https://A.EXAMPLE.com , https://B.example.com ",
    )
    assert got == frozenset({"https://a.example.com", "https://b.example.com"})


def test_origin_allowed_when_policy_off() -> None:
    """Test origin allowed when policy off."""
    allowed: frozenset[str] = frozenset()
    hdr = Headers({"origin": "https://evil.example"})
    assert canvas_collab_websocket_origin_is_allowed(hdr, allowed) is True


def test_origin_rejected_when_not_in_list(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test origin rejected when not in list."""
    monkeypatch.delenv("COLLAB_WS_ALLOW_MISSING_ORIGIN", raising=False)
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    allowed = frozenset({"https://good.example"})
    hdr = Headers({"origin": "https://bad.example"})
    assert canvas_collab_websocket_origin_is_allowed(hdr, allowed) is False


def test_origin_rejected_when_header_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Native clients must send Origin; missing header is not first-party."""
    monkeypatch.delenv("COLLAB_WS_ALLOW_MISSING_ORIGIN", raising=False)
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    allowed = frozenset({"https://good.example"})
    assert canvas_collab_websocket_origin_is_allowed(Headers({}), allowed) is False


def test_origin_allowed_when_matches_public_site(monkeypatch: pytest.MonkeyPatch) -> None:
    """EXTERNAL_BASE_URL is a first-party Origin (Word Voice, watch server URL)."""
    monkeypatch.delenv("COLLAB_WS_ALLOW_MISSING_ORIGIN", raising=False)
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://mg.example.com")
    monkeypatch.setenv("COLLAB_WS_ALLOWED_ORIGINS", "https://app.example.com")
    allowed = load_collab_ws_allowed_origins_env()
    hdr = Headers({"origin": "https://mg.example.com"})
    assert canvas_collab_websocket_origin_is_allowed(hdr, allowed) is True
    evil = Headers({"origin": "https://evil.example"})
    assert canvas_collab_websocket_origin_is_allowed(evil, allowed) is False


def test_http_external_base_url_does_not_allow_http_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    """An http EXTERNAL_BASE_URL does not whitelist the plaintext page origin."""
    monkeypatch.delenv("COLLAB_WS_ALLOW_MISSING_ORIGIN", raising=False)
    monkeypatch.setenv("EXTERNAL_BASE_URL", "http://mg.example.com")
    monkeypatch.setenv("COLLAB_WS_ALLOWED_ORIGINS", "https://app.example.com")
    allowed = load_collab_ws_allowed_origins_env()
    http_origin = Headers({"origin": "http://mg.example.com"})
    https_origin = Headers({"origin": "https://mg.example.com"})
    assert canvas_collab_websocket_origin_is_allowed(http_origin, allowed) is False
    assert canvas_collab_websocket_origin_is_allowed(https_origin, allowed) is True


def test_load_origins_stays_off_without_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    """EXTERNAL_BASE_URL alone does not turn CSWSH policy on."""
    monkeypatch.delenv("COLLAB_WS_ALLOWED_ORIGINS", raising=False)
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://mg.example.com")
    assert load_collab_ws_allowed_origins_env() == frozenset()


def test_www_and_mg_allowed_whenever_policy_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """www and mg HTTPS are first-party even when the allowlist names neither."""
    monkeypatch.delenv("COLLAB_WS_ALLOW_MISSING_ORIGIN", raising=False)
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    monkeypatch.setenv("COLLAB_WS_ALLOWED_ORIGINS", "https://app.example.com")
    allowed = load_collab_ws_allowed_origins_env()
    www = Headers({"origin": "https://www.mindspringedu.com"})
    mg = Headers({"origin": "https://mg.mindspringedu.com"})
    assert canvas_collab_websocket_origin_is_allowed(www, allowed) is True
    assert canvas_collab_websocket_origin_is_allowed(mg, allowed) is True
    http_www = Headers({"origin": "http://www.mindspringedu.com"})
    assert canvas_collab_websocket_origin_is_allowed(http_www, allowed) is False
    http_mg = Headers({"origin": "http://mg.mindspringedu.com"})
    assert canvas_collab_websocket_origin_is_allowed(http_mg, allowed) is False
    other = Headers({"origin": "https://evil.example"})
    assert canvas_collab_websocket_origin_is_allowed(other, allowed) is False


def test_this_servers_https_host_is_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    """A deployment accepts its own page even when the allowlist names another host."""
    monkeypatch.delenv("COLLAB_WS_ALLOW_MISSING_ORIGIN", raising=False)
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    monkeypatch.setenv("COLLAB_WS_ALLOWED_ORIGINS", "https://app.example.com")
    allowed = load_collab_ws_allowed_origins_env()
    bayi = Headers(
        {
            "origin": "https://bayi.mindspringedu.com",
            "host": "bayi.mindspringedu.com",
        }
    )
    explicit_port = Headers(
        {
            "origin": "https://bayi.mindspringedu.com",
            "host": "bayi.mindspringedu.com:443",
        }
    )
    spoofed_forwarded = Headers(
        {
            "origin": "https://evil.example",
            "host": "bayi.mindspringedu.com",
            "x-forwarded-host": "evil.example",
        }
    )
    cross = Headers(
        {
            "origin": "https://bayi.mindspringedu.com",
            "host": "www.mindspringedu.com",
        }
    )
    plaintext = Headers(
        {
            "origin": "http://bayi.mindspringedu.com",
            "host": "bayi.mindspringedu.com",
        }
    )
    loopback = Headers(
        {
            "origin": "http://localhost:9527",
            "host": "localhost:9527",
        }
    )
    other_port = Headers(
        {
            "origin": "http://localhost:3000",
            "host": "localhost:9527",
        }
    )
    assert canvas_collab_websocket_origin_is_allowed(bayi, allowed) is True
    assert canvas_collab_websocket_origin_is_allowed(explicit_port, allowed) is True
    assert canvas_collab_websocket_origin_is_allowed(spoofed_forwarded, allowed) is False
    assert canvas_collab_websocket_origin_is_allowed(cross, allowed) is False
    assert canvas_collab_websocket_origin_is_allowed(plaintext, allowed) is False
    assert canvas_collab_websocket_origin_is_allowed(loopback, allowed) is True
    assert canvas_collab_websocket_origin_is_allowed(other_port, allowed) is False


@pytest.mark.asyncio
async def test_production_www_origin_is_not_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The logged www upgrade must pass even when the allowlist names neither host."""
    monkeypatch.delenv("COLLAB_WS_ALLOW_MISSING_ORIGIN", raising=False)
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    monkeypatch.setenv("COLLAB_WS_ALLOWED_ORIGINS", "https://app.example.com")
    logged = _OriginSocket("https://www.mindspringedu.com")
    folded = _OriginSocket("HTTPS://WWW.MindSpringEdu.com/")
    evil = _OriginSocket("https://evil.example")
    assert await close_ws_if_origin_disallowed(logged, "MindmateSeminar") is False
    assert await close_ws_if_origin_disallowed(folded, "SlideRemote") is False
    assert await close_ws_if_origin_disallowed(evil, "MindmateNotify") is True
    assert not logged.closed
    assert not folded.closed
    assert evil.closed == [(1008, "Cross-origin connection is not allowed")]


@pytest.mark.asyncio
async def test_bayi_origin_on_bayi_host_is_not_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The logged bayi upgrade is this server, even when the allowlist names www."""
    monkeypatch.delenv("COLLAB_WS_ALLOW_MISSING_ORIGIN", raising=False)
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    monkeypatch.setenv("COLLAB_WS_ALLOWED_ORIGINS", "https://www.mindspringedu.com")
    logged = _OriginSocket("https://bayi.mindspringedu.com", host="bayi.mindspringedu.com")
    evil = _OriginSocket("https://evil.example", host="bayi.mindspringedu.com")
    assert await close_ws_if_origin_disallowed(logged, "MindmateNotify") is False
    assert await close_ws_if_origin_disallowed(evil, "SlideRemote") is True
    assert not logged.closed
    assert evil.closed == [(1008, "Cross-origin connection is not allowed")]


@pytest.mark.asyncio
async def test_workshop_session_closing_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test workshop session closing probe."""
    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=b"1")
    monkeypatch.setattr(
        "services.online_collab.lifecycle.online_collab_session_closing.get_async_redis",
        lambda: mock_redis,
    )

    assert await sc.workshop_session_is_closing("ABC123") is True
