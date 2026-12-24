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

from collections.abc import Mapping
from typing import Any, Optional, Protocol
from urllib.parse import urljoin, urlparse, urlunparse

import aiohttp

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_MAX_REDIRECTS = 5
_SAFE_METHODS = frozenset({"GET", "HEAD"})


class DifyHttpSession(Protocol):
    """Session that can issue one HTTP request."""

    def request(self, method: str, url: str, **kwargs: Any) -> Any:
        """Return an async context manager for the response."""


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
    location = ""
    raw_headers = response.headers
    if isinstance(raw_headers, Mapping):
        location = str(raw_headers.get("Location") or "")
    resolved = _next_redirect_url(str(response.url), location)
    if resolved and dify_redirect_allowed(str(response.url), resolved):
        return resolved
    return None


def _drop_request_body(kwargs: dict[str, Any]) -> None:
    """Remove payload fields after a redirect that becomes GET."""
    kwargs.pop("json", None)
    kwargs.pop("data", None)
    headers = kwargs.get("headers")
    if isinstance(headers, dict):
        headers.pop("Content-Type", None)


class DifyHttpRequest:
    """One Dify request that follows safe same-host redirects."""

    def __init__(
        self,
        session: DifyHttpSession,
        method: str,
        url: str,
        kwargs: dict[str, Any],
    ) -> None:
        """Store the session, method, URL, and request options."""
        self._session = session
        self._method = method.upper()
        self._url = url
        self._kwargs = dict(kwargs)
        self._kwargs["allow_redirects"] = False
        self._pending: Any = None

    async def __aenter__(self) -> aiohttp.ClientResponse:
        """Send the request, follow safe redirects, and return the final response."""
        hops = 0
        handed_off = False
        try:
            while True:
                self._pending = self._session.request(self._method, self._url, **self._kwargs)
                response = await self._pending.__aenter__()
                next_url = _safe_redirect_target(response, hops)
                if next_url is None:
                    handed_off = True
                    return response
                status = response.status
                hop_url = str(response.url)
                await response.read()
                await self._pending.__aexit__(None, None, None)
                self._pending = None
                hops += 1
                if not _redirect_keeps_method(status, hop_url, next_url):
                    if self._method not in _SAFE_METHODS:
                        self._method = "GET"
                        _drop_request_body(self._kwargs)
                self._kwargs.pop("params", None)
                self._url = next_url
        finally:
            if not handed_off and self._pending is not None:
                await self._pending.__aexit__(None, None, None)
                self._pending = None

    async def __aexit__(self, *exc: object) -> None:
        """Close the final response context."""
        if self._pending is not None:
            await self._pending.__aexit__(*exc)
            self._pending = None


def dify_http_request(
    session: DifyHttpSession,
    method: str,
    url: str,
    **kwargs: Any,
) -> DifyHttpRequest:
    """
    Issue one Dify request and follow safe same-host redirects.

    ``Authorization`` is sent again on every followed hop. The caller reads
    the final response inside ``async with``.
    """
    return DifyHttpRequest(session, method, url, kwargs)
