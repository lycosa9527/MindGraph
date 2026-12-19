"""Validate and persist organization public subdomains, then sync DNSPod.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from typing import Optional, cast

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Organization
from models.domain.messages import Language, Messages
from services.infrastructure.tencent_dnspod import (
    TencentDnspodApiError,
    delete_school_cname,
    dnspod_credentials_configured,
    ensure_school_cname,
)
from utils.auth.school_public_host import (
    normalize_school_subdomain,
    school_dns_auto_enabled,
    school_dns_cname_target,
    school_public_domain,
    school_public_hostname,
    this_process_serves_school_hosts,
)

logger = logging.getLogger(__name__)


def public_subdomain_list_field(org: Organization) -> dict[str, Optional[str]]:
    """Admin list/detail payload for the school host slug."""
    slug = cast(Optional[str], getattr(org, "public_subdomain", None))
    cleaned = (slug or "").strip() or None
    hostname = school_public_hostname(cleaned) if cleaned else None
    return {
        "public_subdomain": cleaned,
        "public_hostname": hostname,
    }


def parse_requested_public_subdomain(raw: object, lang: Language) -> Optional[str]:
    """Normalize an admin-submitted slug or raise HTTP 400."""
    try:
        return normalize_school_subdomain(raw)
    except ValueError as exc:
        key = "school_subdomain_reserved" if str(exc) == "reserved" else "school_subdomain_invalid"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=Messages.error(key, lang),
        ) from exc


async def assert_public_subdomain_available(
    db: AsyncSession,
    org: Organization,
    subdomain: Optional[str],
    lang: Language,
) -> None:
    """Reject a slug already used by another school."""
    if not subdomain:
        return
    conflict = (
        await db.execute(
            select(Organization).where(
                Organization.public_subdomain == subdomain,
                Organization.id != org.id,
            )
        )
    ).scalar_one_or_none()
    if conflict is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=Messages.error("school_subdomain_exists", lang, subdomain),
        )


async def sync_public_subdomain_dns(
    *,
    org_id: int,
    previous: Optional[str],
    current: Optional[str],
    lang: Language,
) -> None:
    """Create, replace, or delete the DNSPod CNAME when auto DNS is on."""
    if previous == current and not current:
        return
    if not school_dns_auto_enabled():
        return
    if not this_process_serves_school_hosts():
        logger.warning("[SchoolDNS] skipped DNS write: this process does not serve school hosts")
        return
    if not dnspod_credentials_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=Messages.error("school_dns_not_configured", lang),
        )
    domain = school_public_domain()
    target = school_dns_cname_target()
    try:
        if current:
            await ensure_school_cname(
                domain=domain,
                subdomain=current,
                target=target,
                org_id=org_id,
            )
        if previous and previous != current:
            await delete_school_cname(domain=domain, subdomain=previous, org_id=org_id)
    except TencentDnspodApiError as exc:
        logger.error("[SchoolDNS] org %s DNS sync failed: %s", org_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=Messages.error("school_dns_sync_failed", lang),
        ) from exc
