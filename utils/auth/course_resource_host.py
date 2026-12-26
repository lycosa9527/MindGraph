"""Host helpers for the AI course-resource site.

Uploaded HTML runs on a dedicated course host so it cannot read
MindGraph login cookies on ``www``, ``test``, or a school host.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import os
from urllib.parse import urlsplit

from utils.auth.school_public_host import is_school_public_hostname, school_public_domain
from utils.public_https_url import (
    is_loopback_host,
    normalize_external_base_url,
    public_background_base_url,
    strip_leading_http_schemes,
    strip_public_bind_port,
)

COURSE_RESOURCE_HOST_LABEL = "course"
COURSE_RESOURCE_TEST_HOST_LABEL = "course-test"
COURSE_RESOURCE_STAGING_HOST_LABEL = "course-staging"
_LOCAL_COURSE_HOSTS = frozenset({"course.localhost", "course.local"})
_LOCAL_ENVIRONMENTS = frozenset({"development", "dev"})
_TEST_ENVIRONMENTS = frozenset({"test"})
_STAGING_ENVIRONMENTS = frozenset({"staging"})
_FIRST_PARTY_APP_LABELS = frozenset({"www", "mg", "test", "bayi"})


def hostname_from_host_header(host_header: str) -> str:
    """Return the hostname from a Host header."""
    if not isinstance(host_header, str):
        return ""
    host = host_header.split(",")[0].strip().lower()
    if not host:
        return ""
    if host.startswith("["):
        end = host.find("]")
        return host[1:end] if end > 1 else ""
    if ":" in host:
        return host.rsplit(":", 1)[0]
    return host


def is_local_course_bind_host(hostname: str) -> bool:
    """True when a course or app host is reached on the local bind port."""
    name = hostname_from_host_header(hostname)
    if not name:
        return False
    if is_loopback_host(name) or name in _LOCAL_COURSE_HOSTS:
        return True
    return name.endswith(".localhost")


def _external_app_hostname() -> str:
    """Hostname from ``EXTERNAL_BASE_URL``, or empty when unset."""
    base = normalize_external_base_url(os.getenv("EXTERNAL_BASE_URL", ""))
    if not base:
        return ""
    return (urlsplit(base).hostname or "").lower()


def _external_host_hostname() -> str:
    """Hostname from ``EXTERNAL_HOST``, or empty when unset."""
    raw = strip_leading_http_schemes(os.getenv("EXTERNAL_HOST", "") or "").strip()
    if not raw:
        return ""
    return hostname_from_host_header(raw.split("/", 1)[0])


def is_allowed_app_hostname(hostname: str) -> bool:
    """True when ``hostname`` may appear in a course login or return URL."""
    name = hostname_from_host_header(hostname)
    if not name or is_course_resource_hostname(name):
        return False
    if is_loopback_host(name) or name == "localhost" or name.endswith(".localhost"):
        return True
    domain = school_public_domain()
    if name == domain:
        return True
    suffix = f".{domain}"
    if name.endswith(suffix):
        label = name[: -len(suffix)]
        if label in _FIRST_PARTY_APP_LABELS:
            return True
        if is_school_public_hostname(name):
            return True
    return name in {_external_app_hostname(), _external_host_hostname()} - {""}


def course_resource_hostname() -> str:
    """Hostname that serves unpacked course sites."""
    raw = os.getenv("COURSE_RESOURCE_HOST", "").strip().lower().rstrip(".")
    if raw:
        return raw.split(":", 1)[0]
    environment = os.getenv("ENVIRONMENT", "production").strip().lower()
    if environment in _LOCAL_ENVIRONMENTS:
        return "course.localhost"
    domain = school_public_domain()
    app_host = _external_app_hostname()
    if environment in _TEST_ENVIRONMENTS or app_host == f"test.{domain}":
        return f"{COURSE_RESOURCE_TEST_HOST_LABEL}.{domain}"
    if environment in _STAGING_ENVIRONMENTS:
        return f"{COURSE_RESOURCE_STAGING_HOST_LABEL}.{domain}"
    return f"{COURSE_RESOURCE_HOST_LABEL}.{domain}"


def is_course_resource_hostname(hostname: str) -> bool:
    """True when ``hostname`` is the dedicated course-site host."""
    name = hostname_from_host_header(hostname)
    if not name:
        return False
    if name == course_resource_hostname():
        return True
    return name in _LOCAL_COURSE_HOSTS


def is_course_resource_host_header(host_header: str) -> bool:
    """True when the request Host is the course-site host."""
    return is_course_resource_hostname(hostname_from_host_header(host_header))


def origin_for_public_url(scheme: str, host_header: str) -> str:
    """Build an origin from a Host header, dropping ``:9527`` on public hosts."""
    host = (host_header or "").split(",")[0].strip()
    if not host:
        return ""
    cleaned_scheme = "https" if scheme == "https" else "http"
    origin = f"{cleaned_scheme}://{host}".rstrip("/")
    hostname = hostname_from_host_header(host)
    if is_local_course_bind_host(hostname):
        return origin
    return strip_public_bind_port(origin).rstrip("/")


def allowed_app_origin(scheme: str, host_header: str) -> str:
    """Return a public app origin, or empty when the Host is not allowed."""
    hostname = hostname_from_host_header(host_header)
    if not is_allowed_app_hostname(hostname):
        return ""
    return origin_for_public_url(scheme, host_header)


def course_enter_caller_allowed(*, origin: str, referer: str) -> bool:
    """True when POST /enter comes from an allowed MindGraph app host."""
    caller = (origin or "").strip() or (referer or "").strip()
    if not caller:
        return False
    return bool(sanitize_return_origin(caller))


def sanitize_return_origin(origin: str) -> str:
    """Drop the bind port and reject a return origin that is not an app host."""
    raw = (origin or "").strip().rstrip("/")
    if not raw:
        return ""
    parts = urlsplit(raw if "://" in raw else f"https://{raw}")
    host = parts.hostname or ""
    if not host:
        return ""
    scheme = parts.scheme if parts.scheme in {"http", "https"} else "https"
    netloc = parts.netloc or host
    return allowed_app_origin(scheme, netloc)


def app_public_origin() -> str:
    """Public MindGraph origin used when a course-host cookie is missing."""
    origin = public_background_base_url().rstrip("/")
    if origin:
        return origin
    port = os.getenv("PORT", "9527") or "9527"
    return f"http://localhost:{port}"


def course_resource_origin(*, https: bool, port: int | None = None) -> str:
    """Origin for course-site redirects."""
    host = course_resource_hostname()
    local = is_local_course_bind_host(host)
    scheme = "http" if local or not https else "https"
    if local:
        listen = port or int(os.getenv("PORT", "9527") or "9527")
        if listen not in {80, 443}:
            return f"{scheme}://{host}:{listen}"
    return f"{scheme}://{host}"
