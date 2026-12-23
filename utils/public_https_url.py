"""Upgrade public media URLs from http to https.

Loopback hosts stay on the scheme they were given so local Vite and Uvicorn
keep working. Every other host is rewritten to https, including an
``EXTERNAL_BASE_URL`` that was set with ``http://``.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlsplit, urlunsplit

from utils.public_hosts import rewrite_legacy_public_origin

_HTTP_URL_RE = re.compile(r"https?://[^\s\"'<>)]+", re.IGNORECASE)
_PUBLIC_MEDIA_MARKERS = ("/temp_images/", "/zhihui/assets/")


def is_loopback_host(host: str) -> bool:
    """True for localhost and 127.0.0.0/8."""
    name = (host or "").lower().strip()
    if name in ("localhost", "127.0.0.1", "::1"):
        return True
    if name.count(".") == 3 and name.startswith("127."):
        return all(part.isdigit() and 0 <= int(part) <= 255 for part in name.split("."))
    return False


def strip_leading_http_schemes(value: str) -> str:
    """Remove leading http:// and https:// prefixes, repeatedly.

    Some reverse proxies send a full URL in X-Forwarded-Host. The host part
    must not include a scheme, since the caller supplies the scheme separately.
    """
    result = (value or "").strip()
    while True:
        lower = result.lower()
        if lower.startswith("https://"):
            result = result[8:]
        elif lower.startswith("http://"):
            result = result[7:]
        else:
            break
    return result


def collapse_double_scheme_base_url(value: str) -> str:
    """Fix EXTERNAL_BASE_URL values like http://https://host when mis-set."""
    result = (value or "").strip()
    for _ in range(3):
        lower = result.lower()
        if lower.startswith("http://https://"):
            result = result[7:]
        elif lower.startswith("https://http://"):
            result = result[8:]
        else:
            break
    return result.rstrip("/")


def _strip_redundant_trailing_api_path(base: str) -> str:
    """Drop a mistaken trailing /api so links are not .../api/api/..."""
    trimmed = (base or "").strip().rstrip("/")
    if len(trimmed) >= 4 and trimmed[-4:].lower() == "/api":
        return trimmed[:-4].rstrip("/")
    return trimmed


def normalize_external_base_url(value: str) -> str:
    """Canonical public site base.

    Fixes a doubled scheme, trims slashes, drops a mistaken trailing ``/api``,
    and requires an http(s) scheme (otherwise empty). A public http base is
    returned as https. Loopback stays http.
    """
    collapsed = collapse_double_scheme_base_url(value)
    if not collapsed:
        return ""
    no_dup_api = _strip_redundant_trailing_api_path(collapsed)
    low = no_dup_api.lower()
    if not (low.startswith("http://") or low.startswith("https://")):
        return ""
    return rewrite_legacy_public_origin(upgrade_public_http_url(no_dup_api))


def _host_has_traditional_port(authority: str) -> bool:
    """True if authority looks like hostname:port (one colon, port 1-65535).

    Avoids appending :PORT from env when EXTERNAL_HOST is already
    e.g. main.example.com:9527.
    """
    if not authority or authority.count(":") != 1 or authority.startswith("["):
        return False
    _host, port_s = authority.rsplit(":", 1)
    if not _host or not port_s.isdigit():
        return False
    port = int(port_s)
    return 1 <= port <= 65535


def authority_for_public_url(authority: str) -> str:
    """Build host[:port] for a public URL when EXTERNAL_BASE_URL is unset.

    ``PORT`` is the process bind port (e.g. 9527), not the public URL port.
    Behind a reverse proxy, clients use 443/80; public links must not add
    :9527. Localhost links still need the bind port to reach the API.

    Set ``EXTERNAL_PUBLIC_PORT`` to force a non-default port on a public
    hostname (rare; prefer ``EXTERNAL_BASE_URL`` for full control).
    """
    auth = (authority or "").strip()
    if not auth:
        return f"localhost:{os.getenv('PORT', '9527')}"
    if _host_has_traditional_port(auth):
        return auth
    if is_loopback_host(auth):
        return f"{auth}:{os.getenv('PORT', '9527')}"
    public_port = (os.getenv("EXTERNAL_PUBLIC_PORT") or "").strip()
    if public_port.isdigit() and 1 <= int(public_port) <= 65535:
        return f"{auth}:{int(public_port)}"
    return auth


def public_background_base_url() -> str:
    """Public origin for jobs that mint a fetch URL without an HTTP request.

    Prefers ``EXTERNAL_BASE_URL``. Otherwise builds from ``EXTERNAL_HOST``
    with the same host and port rules as temp-image links: a public host
    uses https and omits the process bind port. Loopback keeps http and
    ``PORT``. Returns empty when neither env value is set.
    """
    external_base = normalize_external_base_url(os.getenv("EXTERNAL_BASE_URL", ""))
    if external_base:
        return strip_public_bind_port(external_base)
    raw_host = strip_leading_http_schemes(os.getenv("EXTERNAL_HOST", "") or "").strip()
    if not raw_host:
        return ""
    public_authority = authority_for_public_url(raw_host)
    host_name = public_authority
    if _host_has_traditional_port(public_authority):
        host_name = public_authority.rsplit(":", 1)[0]
    scheme = "http" if is_loopback_host(host_name) else "https"
    built = f"{scheme}://{public_authority}"
    return strip_public_bind_port(rewrite_legacy_public_origin(upgrade_public_http_url(built)))


def strip_public_bind_port(url: str) -> str:
    """Drop the process bind port from a public origin.

    ``PORT`` (default 9527) is the Uvicorn listen port. Reverse-proxy hosts
    serve HTTPS on 443, so a public fetch URL must not keep ``:9527``.
    Loopback origins keep the bind port so local API calls still work.
    """
    raw = (url or "").strip()
    parts = urlsplit(raw)
    host = (parts.hostname or "").lower()
    if not host or is_loopback_host(host):
        return raw
    bind = (os.getenv("PORT", "9527") or "9527").strip()
    if parts.port is None or str(parts.port) != bind:
        return raw
    netloc = f"[{host}]" if ":" in host else host
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def upgrade_public_http_url(url: str) -> str:
    """Return ``url`` with https when the host is not loopback."""
    raw = (url or "").strip()
    parts = urlsplit(raw)
    if parts.scheme.lower() != "http":
        return raw
    host = (parts.hostname or "").lower()
    if not host or is_loopback_host(host):
        return raw
    port = parts.port
    if port in (None, 80):
        netloc = f"[{host}]" if ":" in host else host
    else:
        netloc = parts.netloc
    return urlunsplit(("https", netloc, parts.path, parts.query, parts.fragment))


def upgrade_public_media_url(url: str) -> str:
    """Upgrade http to https for temp-image and Zhihui asset URLs."""
    raw = (url or "").strip()
    path = urlsplit(raw).path.lower()
    if not any(marker in path for marker in _PUBLIC_MEDIA_MARKERS):
        return raw
    return rewrite_legacy_public_origin(upgrade_public_http_url(raw))


def upgrade_public_media_urls_in_text(text: str) -> str:
    """Rewrite public temp-image and asset links to https on www."""

    def _replace(match: re.Match[str]) -> str:
        return upgrade_public_media_url(match.group(0))

    return _HTTP_URL_RE.sub(_replace, text or "")
