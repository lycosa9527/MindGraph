"""
Optional ``Origin`` allowlist for canvas-collab WebSocket upgrades.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import os
from typing import Any, FrozenSet
from urllib.parse import urlsplit

from starlette.datastructures import Headers

from utils.public_hosts import FIRST_PARTY_HTTPS_ORIGINS
from utils.public_https_url import (
    is_loopback_host,
    normalize_external_base_url,
    strip_leading_http_schemes,
)
from utils.ws_limits import WS_CLIENT_GONE_ERRORS

logger = logging.getLogger(__name__)


def normalize_origin_header(origin: str) -> str:
    """Lowercase scheme and host portion for comparisons."""
    trimmed = origin.strip()
    if not trimmed:
        return ""
    lowered = trimmed.lower()
    if lowered.endswith("/"):
        return lowered[:-1]
    return lowered


def parse_collab_ws_allowed_origins(raw: str | None) -> FrozenSet[str]:
    """
    Parse ``COLLAB_WS_ALLOWED_ORIGINS`` (comma-separated full origins).

    Example: ``https://app.example.com,https://staging.example.com``
    Empty or unset env → enforcement disabled (backward compatible).
    """
    if not raw:
        return frozenset()
    parts = []
    for piece in raw.split(","):
        norm = normalize_origin_header(piece)
        if norm:
            parts.append(norm)
    return frozenset(parts)


def first_party_ws_origins_from_env() -> FrozenSet[str]:
    """Public site origin from ``EXTERNAL_BASE_URL`` (Word Voice, ESP32 watch).

    A public ``http://`` base is stored as ``https://``. An ``http`` page origin
    stays rejected.
    """
    base = normalize_external_base_url(os.environ.get("EXTERNAL_BASE_URL") or "")
    return parse_collab_ws_allowed_origins(base)


def expand_mindgraph_https_siblings(origins: FrozenSet[str]) -> FrozenSet[str]:
    """Both public HTTPS hosts are first-party whenever the CSWSH allowlist is on.

    The canonical site is ``www``. The legacy ``mg`` name is the same app.
    The allowlist does not need to name either host. An empty set stays empty
    so the policy stays off. Plain ``http`` is not added.
    """
    if not origins:
        return origins
    return frozenset(origins | FIRST_PARTY_HTTPS_ORIGINS)


def load_collab_ws_allowed_origins_env() -> FrozenSet[str]:
    """Load CSWSH allowlist; policy off when ``COLLAB_WS_ALLOWED_ORIGINS`` is empty."""
    configured = parse_collab_ws_allowed_origins(os.environ.get("COLLAB_WS_ALLOWED_ORIGINS"))
    if not configured:
        return frozenset()
    return expand_mindgraph_https_siblings(frozenset(configured | first_party_ws_origins_from_env()))


def _host_port(raw_host: str) -> tuple[str, int | None]:
    """Hostname and port from a ``Host`` header value."""
    raw = strip_leading_http_schemes(raw_host).split(",")[0].strip()
    if not raw:
        return "", None
    parts = urlsplit(raw if "://" in raw else f"//{raw}")
    return (parts.hostname or "").lower(), parts.port


def _ports_match(scheme: str, header_port: int | None, origin_port: int | None) -> bool:
    """Treat the scheme's default port as omitted."""
    default = 443 if scheme == "https" else 80
    left = default if header_port in (None, default) else header_port
    right = default if origin_port in (None, default) else origin_port
    return left == right


def _origin_matches_this_server(origin: str, headers: Headers) -> bool:
    """True when the page origin is the ``Host`` on this upgrade.

    Browsers set ``Host`` to the WebSocket URL, and the reverse proxy keeps the
    public name there (``proxy_set_header Host $host``). ``X-Forwarded-Host`` is
    not consulted: a direct client can set it, and this app only trusts
    forwarded headers from a proxy peer. Public hosts must be ``https``.
    Loopback may be ``http`` when the host and port are the same.
    """
    parts = urlsplit(origin)
    scheme = parts.scheme.lower()
    origin_host = (parts.hostname or "").lower()
    if scheme not in ("http", "https") or not origin_host:
        return False
    if scheme != "https" and not is_loopback_host(origin_host):
        return False
    host, port = _host_port(headers.get("host") or "")
    return host == origin_host and _ports_match(scheme, port, parts.port)


def canvas_collab_websocket_origin_is_allowed(
    headers: Headers,
    allowed_normalized: FrozenSet[str],
) -> bool:
    """
    Returns whether the upgrade ``Origin`` is permitted.

    When ``allowed_normalized`` is empty, returns True (policy off).
    When policy is active, browsers send ``Origin``; missing header fails.
    The public site (``EXTERNAL_BASE_URL``) is also first-party — same host as
    the Word Voice dialog and the watch's configured server URL.
    An HTTPS ``Origin`` whose host and port equal this request's ``Host`` is
    first-party too, so ``bayi``, ``test``, or any other deployment accepts the
    page that opened the socket. Plain ``http`` on a public host stays rejected.
    Native / test clients without ``Origin`` can set
    ``COLLAB_WS_ALLOW_MISSING_ORIGIN=1`` to permit empty header when policy is on.
    """
    if not allowed_normalized:
        return True

    missing_ok = os.environ.get("COLLAB_WS_ALLOW_MISSING_ORIGIN", "0").lower() in ("1", "true", "yes")

    raw = headers.get("origin")
    if not raw or not raw.strip():
        return bool(missing_ok)

    cand = normalize_origin_header(raw)
    if _origin_matches_this_server(cand, headers):
        return True
    permitted = expand_mindgraph_https_siblings(frozenset(allowed_normalized | first_party_ws_origins_from_env()))
    return cand in permitted


async def close_ws_if_origin_disallowed(websocket: Any, context: str) -> bool:
    """Close the WebSocket and return True when its ``Origin`` is not allowed.

    Shares the ``COLLAB_WS_ALLOWED_ORIGINS`` allowlist so every
    cookie-authenticated WS endpoint (collab, ASR, translate, chat) enforces
    one CSWSH policy. Returns False (allowed) when policy is off or the Origin
    matches. The caller must stop processing when this returns True.
    """
    allowed = load_collab_ws_allowed_origins_env()
    if canvas_collab_websocket_origin_is_allowed(websocket.headers, allowed):
        return False
    logger.warning(
        "[%s] WebSocket origin rejected (CSWSH guard) origin=%s host=%s",
        context,
        websocket.headers.get("origin"),
        websocket.headers.get("host"),
    )
    try:
        await websocket.close(code=1008, reason="Cross-origin connection is not allowed")
    except WS_CLIENT_GONE_ERRORS as exc:
        logger.debug("[%s] origin-reject close failed: %s", context, exc)
    return True
