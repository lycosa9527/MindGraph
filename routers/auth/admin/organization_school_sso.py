"""Admin API for per-organization school-platform SSO."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from routers.auth.dependencies import (
    get_async_db_with_request_rls as _panel_db,
    require_global_organizations_edit,
    require_global_organizations_read,
)
from models.domain.auth import Organization
from services.auth.school_sso.org_config import load_org_sso_row
from services.auth.school_sso.org_config_admin import (
    SchoolSsoConfigError,
    admin_sso_payload,
    save_org_sso_config,
)
from services.redis.cache.redis_org_cache import org_cache
from services.utils.error_types import DATABASE_ERRORS
from utils.auth.admin_scope import AdminScope

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/organizations", tags=["Admin School SSO"])


class OrganizationSchoolSsoResponse(BaseModel):
    """School SSO settings for one organization. Secret is never included."""

    organization_id: int
    enabled: bool = False
    locked: bool = False
    slug: str = ""
    authorize_url: str = ""
    token_url: str = ""
    userinfo_url: str = ""
    client_id: str = ""
    client_secret_set: bool = False
    scope: str = "openid profile"
    jump_url: str = ""
    login_url: str = ""
    callback_url: str = ""


class OrganizationSchoolSsoUpdate(BaseModel):
    """Patch body for org school SSO settings."""

    enabled: bool = False
    locked: bool = False
    slug: str = ""
    authorize_url: str = Field("", alias="authorizeUrl")
    token_url: str = Field("", alias="tokenUrl")
    userinfo_url: str = Field("", alias="userinfoUrl")
    client_id: str = Field("", alias="clientId")
    client_secret: str | None = Field(None, alias="clientSecret")
    clear_client_secret: bool = Field(False, alias="clearClientSecret")
    scope: str = "openid profile"
    jump_url: str = Field("", alias="jumpUrl")

    model_config = {"populate_by_name": True}


@router.get("/{org_id}/school-sso", response_model=OrganizationSchoolSsoResponse)
async def get_organization_school_sso(
    org_id: int,
    request: Request,
    _scope: AdminScope = Depends(require_global_organizations_read),
    db: AsyncSession = Depends(_panel_db),
):
    """Load school SSO settings for one organization."""
    try:
        row = await load_org_sso_row(db, org_id)
        org = await db.get(Organization, int(org_id))
        return admin_sso_payload(org_id, row, str(request.base_url), org)
    except DATABASE_ERRORS as exc:
        logger.error("Failed to load school SSO config: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="load_failed",
        ) from exc


@router.put("/{org_id}/school-sso", response_model=OrganizationSchoolSsoResponse)
async def update_organization_school_sso(
    org_id: int,
    body: OrganizationSchoolSsoUpdate,
    request: Request,
    _scope: AdminScope = Depends(require_global_organizations_edit),
    db: AsyncSession = Depends(_panel_db),
):
    """Save school SSO settings for one organization."""
    try:
        row = await save_org_sso_config(db, org_id, body.model_dump())
        await db.commit()
        org = await db.get(Organization, int(org_id))
        if org is not None:
            await org_cache.write_through(org, org.code, org.invitation_code)
        return admin_sso_payload(org_id, row, str(request.base_url), org)
    except SchoolSsoConfigError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DATABASE_ERRORS as exc:
        await db.rollback()
        logger.error("Failed to save school SSO config: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="save_failed",
        ) from exc
