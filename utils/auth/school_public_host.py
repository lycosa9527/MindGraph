"""School public hostname helpers.

A school slug ``yannan`` maps to ``yannan.mindspringedu.com`` when
``SCHOOL_PUBLIC_DOMAIN`` is that parent domain.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import os
import re
from typing import Optional
from urllib.parse import urlparse

from utils.public_hosts import FIRST_PARTY_PUBLIC_HOSTS
from utils.public_https_url import normalize_external_base_url

_SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")

# Exact DNS labels already used on mindspringedu.com, plus common reserved names.
RESERVED_SCHOOL_SUBDOMAINS = frozenset(
    {
        "www",
        "mg",
        "test",
        "bayi",
        "dify",
        "dify-backup",
        "neo",
        "neodify",
        "novdify",
        "media",
        "course",
        "course-test",
        "course-staging",
        "cosbucket",
        "ossbucket",
        "bucket",
        "chashan",
        "zds",
        "mail",
        "send",
        "smtp",
        "imap",
        "pop",
        "ftp",
        "api",
        "admin",
        "npm",
        "ns",
        "mx",
        "localhost",
    }
)


def school_public_domain() -> str:
    """Parent domain for school hosts, without a trailing dot."""
    raw = os.getenv("SCHOOL_PUBLIC_DOMAIN", "mindspringedu.com").strip().lower().rstrip(".")
    return raw or "mindspringedu.com"


def school_dns_auto_enabled() -> bool:
    """True when saving a slug should create or update the DNSPod record."""
    return os.getenv("SCHOOL_DNS_AUTO", "").strip().lower() in {"1", "true", "yes", "on"}


def school_dns_cname_target() -> str:
    """CNAME target for a school host, with a trailing dot."""
    raw = os.getenv("SCHOOL_DNS_CNAME_TARGET", "").strip().lower()
    if not raw:
        raw = f"www.{school_public_domain()}"
    return raw if raw.endswith(".") else f"{raw}."


def normalize_school_subdomain(raw: object) -> Optional[str]:
    """Return a lowercase slug, or None when the value is empty."""
    if raw is None:
        return None
    text = str(raw).strip().lower()
    if not text:
        return None
    if text.endswith("."):
        text = text[:-1]
    domain = school_public_domain()
    suffix = f".{domain}"
    if text.endswith(suffix):
        text = text[: -len(suffix)]
    if "." in text:
        raise ValueError("invalid")
    if not _SLUG_RE.fullmatch(text):
        raise ValueError("invalid")
    if text in RESERVED_SCHOOL_SUBDOMAINS:
        raise ValueError("reserved")
    return text


def school_public_hostname(subdomain: str) -> str:
    """Return ``slug.parent-domain``."""
    return f"{subdomain}.{school_public_domain()}"


def school_public_origin(subdomain: str) -> str:
    """HTTPS origin for a school host."""
    return f"https://{school_public_hostname(subdomain)}"


def school_origin_from_request_host(host_header: str) -> Optional[str]:
    """HTTPS origin when ``Host`` is a school label, else None."""
    slug = subdomain_from_request_host(host_header)
    if not slug:
        return None
    return school_public_origin(slug)


def is_school_public_hostname(hostname: str) -> bool:
    """True when the hostname is a school label under the parent domain."""
    return subdomain_from_request_host(hostname) is not None


def this_process_serves_school_hosts() -> bool:
    """True when this process is the production app behind school CNAMEs.

    The test and Bayi servers keep their own ``EXTERNAL_BASE_URL`` and must
    not treat a school hostname as local disk.
    """
    external_base = normalize_external_base_url(os.getenv("EXTERNAL_BASE_URL", ""))
    if not external_base:
        return True
    host = (urlparse(external_base).hostname or "").lower()
    if host in FIRST_PARTY_PUBLIC_HOSTS:
        return True
    domain = school_public_domain()
    return host == domain or is_school_public_hostname(host)


def school_trusted_host_pattern() -> str:
    """Starlette ``ALLOWED_HOSTS`` pattern for every school label."""
    return f"*.{school_public_domain()}"


def school_cors_origin_regex() -> str:
    """HTTPS origins for saved-style school labels, excluding reserved prefixes."""
    reserved = "|".join(re.escape(label) for label in sorted(RESERVED_SCHOOL_SUBDOMAINS))
    domain = re.escape(school_public_domain())
    slug = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    return rf"^https://(?!(?:{reserved})\.){slug}\.{domain}$"


def subdomain_from_request_host(host_header: str) -> Optional[str]:
    """Extract a school slug from a request Host header, if it is one."""
    host = (host_header or "").split(",")[0].strip().lower()
    if not host:
        return None
    if ":" in host and not host.startswith("["):
        host = host.rsplit(":", 1)[0]
    domain = school_public_domain()
    suffix = f".{domain}"
    if not host.endswith(suffix):
        return None
    slug = host[: -len(suffix)]
    if not slug or "." in slug:
        return None
    try:
        return normalize_school_subdomain(slug)
    except ValueError:
        return None
