"""PWA web app manifest helpers (origin resolution + manifest payload).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import os

from fastapi import Request

from utils.auth.request_helpers import is_https
from utils.auth.school_public_host import school_origin_from_request_host
from utils.public_hosts import rewrite_legacy_public_origin
from utils.public_https_url import (
    normalize_external_base_url,
    strip_leading_http_schemes,
    upgrade_public_http_url,
)


def public_site_origin_from_request(request: Request) -> str:
    """Resolve the public origin for the manifest, skill zip, and add-in.

    Public hosts are https. A legacy ``mg`` host is rewritten to ``www``.
    A school host keeps that origin so an installed app opens the school site.
    """
    school_origin = school_origin_from_request_host(request.headers.get("Host") or "")
    if school_origin:
        return school_origin

    external_base = normalize_external_base_url(os.getenv("EXTERNAL_BASE_URL", ""))
    if external_base:
        return external_base

    forwarded_proto = (request.headers.get("X-Forwarded-Proto") or "").strip()
    forwarded_host_raw = (request.headers.get("X-Forwarded-Host") or "").strip()
    if forwarded_proto and forwarded_host_raw:
        host_only = strip_leading_http_schemes(forwarded_host_raw).strip().rstrip("/")
        if host_only:
            built = upgrade_public_http_url(f"{forwarded_proto}://{host_only}")
            return rewrite_legacy_public_origin(built)

    scheme = "https" if is_https(request) else request.url.scheme
    raw_host = strip_leading_http_schemes(request.headers.get("Host") or request.url.netloc or "localhost")
    host = raw_host.split(",")[0].strip().rstrip("/")
    built = upgrade_public_http_url(f"{scheme}://{host}".rstrip("/"))
    return rewrite_legacy_public_origin(built)


def build_pwa_manifest(origin: str) -> dict:
    """Build manifest JSON with absolute start_url/id so installed apps open the live origin."""
    base = origin.rstrip("/")
    return {
        "name": "MindGraph",
        "short_name": "MindGraph",
        "description": "AI-powered mind mapping and teaching platform",
        "lang": "en",
        "dir": "ltr",
        "theme_color": "#1c1917",
        "background_color": "#1c1917",
        "display": "standalone",
        "display_override": ["standalone", "minimal-ui"],
        "orientation": "any",
        "prefer_related_applications": False,
        "categories": ["education", "productivity"],
        "start_url": f"{base}/",
        "scope": "/",
        "id": f"{base}/",
        "icons": [
            {
                "src": "/pwa-192x192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "/pwa-512x512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            },
            {
                "src": "/pwa-512x512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
