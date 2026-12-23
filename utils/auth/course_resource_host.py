"""Host helpers for the AI course-resource site.

Uploaded HTML runs on ``course.mindspringedu.com`` so it cannot read
MindGraph login cookies on ``www`` or a school host.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import os

from utils.auth.school_public_host import school_public_domain

COURSE_RESOURCE_HOST_LABEL = "course"
_LOCAL_COURSE_HOSTS = frozenset({"course.localhost", "course.local"})


def course_resource_hostname() -> str:
    """Hostname that serves unpacked course sites."""
    raw = os.getenv("COURSE_RESOURCE_HOST", "").strip().lower().rstrip(".")
    if raw:
        return raw.split(":", 1)[0]
    environment = os.getenv("ENVIRONMENT", "production").strip().lower()
    if environment in {"development", "dev", "test", "staging"}:
        return "course.localhost"
    return f"{COURSE_RESOURCE_HOST_LABEL}.{school_public_domain()}"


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


def course_resource_origin(*, https: bool, port: int | None = None) -> str:
    """Origin for course-site redirects."""
    host = course_resource_hostname()
    local = host in _LOCAL_COURSE_HOSTS or host.endswith(".localhost")
    scheme = "http" if local or not https else "https"
    if local:
        listen = port or int(os.getenv("PORT", "9527") or "9527")
        if listen not in {80, 443}:
            return f"{scheme}://{host}:{listen}"
    return f"{scheme}://{host}"
