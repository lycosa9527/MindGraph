"""Dify HTTP requests that keep Authorization across same-host redirects.

Main Dify may be ``http://`` on a LAN address when the app and Dify share a
host. Backup Dify is often ``https://`` on another server. URLs are used as
configured: LAN HTTP stays HTTP.

aiohttp follows redirects by default and drops ``Authorization`` when the
scheme or host changes. An ``http://`` backup URL that 301s to ``https://``
then arrives with no Bearer token, and Dify returns
``Authorization header must be provided and start with 'Bearer'``.

This helper turns off automatic redirects, follows only same-host hops
(including HTTP to HTTPS), and re-sends the original headers. HTTPS to HTTP
and cross-host redirects are left unfollowed so the API key is not leaked.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Optional
from urllib.parse import urljoin, urlparse, urlunparse

import aiohttp

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_MAX_REDIRECTS = 5
_SAFE_METHODS = frozenset({"GET", "HEAD"})


def dify_redirect_allowed(current_url: str, next_url: str) -> bool:
    """True when *next_url* stays on the same host and does not downgrade TLS."""
    current = urlparse(current_url)
    nxt = urlparse(next_url)
    if not current.hostname or not nxt.hostname:
        return False
    if current.hostname.lower() != nxt.hostname.lower():
        return False
    if current.scheme == nxt.scheme:
        return nxt.scheme in {"http", "https"}
    return current.scheme == "http" and nxt.scheme == "https"


def _redirect_keeps_method(status: int, current_url: str, next_url: str) -> bool:
    """Keep method on 307/308 and on a same-host HTTP-to-HTTPS upgrade."""
    if status in {307, 308}:
        return True
    current = urlparse(current_url)
    nxt = urlparse(next_url)
    return current.scheme == "http" and nxt.scheme == "https"


def _next_redirect_url(current_url: str, location: str) -> Optional[str]:
    """Resolve a Location header against the URL that produced the redirect."""
    target = (location or "").strip()
    if not target:
        return None
    resolved = urljoin(current_url, target)
    current = urlparse(current_url)
    nxt = urlparse(resolved)
    if current.query and not nxt.query:
        resolved = urlunparse((nxt.scheme, nxt.netloc, nxt.path, nxt.params, current.query, nxt.fragment))
    return resolved


def _safe_redirect_target(response: aiohttp.ClientResponse, hops: int) -> Optional[str]:
    """Return the next URL when this response is a safe same-host redirect."""
    if response.status not in _REDIRECT_STATUSES or hops >= _MAX_REDIRECTS:
        return None
    resolved = _next_redirect_url(str(response.url), response.headers.get("Location", ""))
    if resolved and dify_redirect_allowed(str(response.url), resolved):
        return resolved
    return None


def _drop_request_body(kwargs: dict[str, Any]) -> None:
    """Remove payload fields after a redirect that becomes GET."""
    kwargs.pop("json", None)
    kwargs.pop("data", None)
    headers = kwargs.get("headers")
    if isinstance(headers, dict):
        kwargs["headers"] = {key: value for key, value in headers.items() if key.lower() != "content-type"}


@asynccontextmanager
async def dify_http_request(
    session: aiohttp.ClientSession,
    method: str,
    url: str,
    **kwargs: Any,
) -> AsyncIterator[aiohttp.ClientResponse]:
    """
    Issue one Dify request and follow safe same-host redirects.

    ``Authorization`` is sent again on every followed hop. The caller reads
    the final response inside ``async with``.
    """
    method = method.upper()
    kwargs["allow_redirects"] = False
    hops = 0
    next_url: str | None = url
    while next_url is not None:
        async with session.request(method, next_url, **kwargs) as response:
            next_url = _safe_redirect_target(response, hops)
            if next_url is not None:
                await response.read()
                if method not in _SAFE_METHODS and not _redirect_keeps_method(
                    response.status, str(response.url), next_url
                ):
                    method = "GET"
                    _drop_request_body(kwargs)
                kwargs.pop("params", None)
                hops += 1
                continue
            yield response
