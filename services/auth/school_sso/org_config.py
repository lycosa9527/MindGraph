"""Load and validate per-organization school SSO OAuth settings."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Organization
from models.domain.school_sso import SCHOOL_SSO_BAYI, OrganizationSchoolSsoConfig
from services.auth.school_sso.oauth_config import (
    SchoolOAuthSettings,
    oauth_settings_ready,
)
from services.utils.error_types import DATABASE_ERRORS
from utils.auth.org_subscription import is_org_subscription_expired
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

_SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,31}$")
_RESERVED_SLUGS = frozenset({SCHOOL_SSO_BAYI, "loginbyxz", "www", "callback"})


def normalize_school_sso_slug(raw: str | None) -> str:
    """Return a lowercase slug, or empty when the value is unusable."""
    slug = (raw or "").strip().lower()
    if not slug or slug in _RESERVED_SLUGS or _SLUG_RE.fullmatch(slug) is None:
        return ""
    return slug


def https_oauth_url(raw: str | None) -> str:
    """Return an absolute HTTPS URL, or empty."""
    text = (raw or "").strip()
    if not text or any(char.isspace() for char in text) or "\\" in text or "#" in text:
        return ""
    try:
        parsed = urlsplit(text)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None:
            return ""
        if parsed.port == 0:
            return ""
    except ValueError:
        return ""
    return text


def school_org_available(org: Organization) -> bool:
    """Apply the same organization policy at discovery, login and resume."""
    return org.is_active is not False and not is_org_subscription_expired(org)


def org_portal_name(org: Organization | None, fallback: str = "") -> str:
    """Display name for 校外登录: organization display name, else internal name."""
    if org is None:
        return (fallback or "").strip()
    return (org.display_name or org.name or fallback or "").strip()


def settings_from_org_row(
    row: OrganizationSchoolSsoConfig,
    org: Organization | None,
) -> SchoolOAuthSettings | None:
    """Map one enabled org row onto the shared OAuth client settings."""
    slug = normalize_school_sso_slug(row.slug)
    if not slug or not row.enabled or org is None or not school_org_available(org):
        return None
    org_name = org_portal_name(org)
    org_code = (org.code or "").strip()
    return SchoolOAuthSettings(
        slug=slug,
        client_id=(row.client_id or "").strip(),
        client_secret=(row.client_secret or "").strip(),
        authorize_url=https_oauth_url(row.authorize_url),
        token_url=https_oauth_url(row.token_url),
        userinfo_url=https_oauth_url(row.userinfo_url),
        scope=(row.scope or "").strip() or "openid profile",
        org_code=org_code or f"ORG-{row.organization_id}",
        org_name=org_name or slug,
        org_id=int(row.organization_id),
    )


async def load_org_sso_row(
    db: AsyncSession,
    organization_id: int,
) -> OrganizationSchoolSsoConfig | None:
    """Return the SSO config row for one organization."""
    result = await db.execute(
        select(OrganizationSchoolSsoConfig).where(OrganizationSchoolSsoConfig.organization_id == int(organization_id))
    )
    return result.scalar_one_or_none()


async def load_org_sso_row_by_slug(
    db: AsyncSession,
    slug: str,
) -> OrganizationSchoolSsoConfig | None:
    """Return the SSO config row for a public slug."""
    key = normalize_school_sso_slug(slug)
    if not key:
        return None
    result = await db.execute(select(OrganizationSchoolSsoConfig).where(OrganizationSchoolSsoConfig.slug == key))
    return result.scalar_one_or_none()


async def list_enabled_org_sso_rows(
    db: AsyncSession,
) -> list[tuple[OrganizationSchoolSsoConfig, Organization]]:
    """Enabled school SSO rows with their organizations."""
    result = await db.execute(
        select(OrganizationSchoolSsoConfig, Organization)
        .join(Organization, Organization.id == OrganizationSchoolSsoConfig.organization_id)
        .where(
            OrganizationSchoolSsoConfig.enabled.is_(True),
            Organization.is_active.is_(True),
        )
        .order_by(OrganizationSchoolSsoConfig.slug)
    )
    return list(result.all())


async def resolve_school_oauth_settings(slug: str) -> SchoolOAuthSettings | None:
    """Load the admin-saved org client for this slug."""
    key = normalize_school_sso_slug(slug)
    if not key:
        return None
    try:
        async with system_rls_session() as db:
            row = await load_org_sso_row_by_slug(db, key)
            if row is not None:
                org = await db.get(Organization, int(row.organization_id))
                return settings_from_org_row(row, org)
    except DATABASE_ERRORS as exc:
        logger.warning("School SSO org config lookup failed slug=%s: %s", key, exc)
    return None


async def list_portal_oauth_schools() -> list[dict[str, Any]]:
    """Portal rows for organizations whose SSO toggle is on."""
    rows: list[dict[str, Any]] = []
    try:
        async with system_rls_session() as db:
            for config, org in await list_enabled_org_sso_rows(db):
                settings = settings_from_org_row(config, org)
                if settings is None:
                    continue
                rows.append(
                    {
                        "slug": settings.slug,
                        "name": org_portal_name(org, settings.org_name),
                        "name_key": "",
                        "ready": oauth_settings_ready(settings),
                    }
                )
    except DATABASE_ERRORS as exc:
        logger.warning("School SSO portal org list failed: %s", exc)
    return rows
