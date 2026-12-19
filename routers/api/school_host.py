"""Public lookup of the school bound to this request Host.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import select

from models.domain.auth import Organization
from utils.auth.school_public_host import (
    school_public_domain,
    school_public_hostname,
    subdomain_from_request_host,
)
from utils.db.session_open import system_rls_session

router = APIRouter(prefix="/config", tags=["config"])


class SchoolHostResponse(BaseModel):
    """School context for the current browser host."""

    school_public_domain: str
    subdomain: Optional[str] = None
    hostname: Optional[str] = None
    organization_id: Optional[int] = None
    display_name: Optional[str] = None
    invitation_code: Optional[str] = None


@router.get("/school-host", response_model=SchoolHostResponse)
async def get_school_host(request: Request) -> SchoolHostResponse:
    """Return the school for ``yannan.mindspringedu.com``, if one is saved."""
    domain = school_public_domain()
    slug = subdomain_from_request_host(request.headers.get("host") or "")
    if not slug:
        return SchoolHostResponse(school_public_domain=domain)
    async with system_rls_session() as db:
        org = (await db.execute(select(Organization).where(Organization.public_subdomain == slug))).scalar_one_or_none()
    if org is None or not org.is_active:
        return SchoolHostResponse(school_public_domain=domain)
    display = (org.display_name or org.name or "").strip() or None
    invite = (org.invitation_code or "").strip() or None
    return SchoolHostResponse(
        school_public_domain=domain,
        subdomain=slug,
        hostname=school_public_hostname(slug),
        organization_id=int(org.id),
        display_name=display,
        invitation_code=invite,
    )
