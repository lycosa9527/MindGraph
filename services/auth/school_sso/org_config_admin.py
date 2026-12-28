"""Admin read/write helpers for per-organization school SSO settings."""

from __future__ import annotations

from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Organization
from models.domain.school_sso import OrganizationSchoolSsoConfig
from services.auth.school_sso.oauth_pkce import oauth_redirect_uri
from services.auth.school_sso.org_config import (
    https_oauth_url,
    load_org_sso_row,
    load_org_sso_row_by_slug,
    normalize_school_sso_slug,
)
from services.auth.school_sso.portal import school_jump_url, school_sso_public_origin


class SchoolSsoConfigError(ValueError):
    """Rejected admin SSO payload."""


def _blank_row(organization_id: int) -> OrganizationSchoolSsoConfig:
    """Unsaved defaults for an organization that has never opened SSO."""
    return OrganizationSchoolSsoConfig(organization_id=int(organization_id), enabled=False)


def admin_sso_payload(
    organization_id: int,
    row: OrganizationSchoolSsoConfig | None,
    request_base: str,
    org: Organization | None = None,
) -> dict[str, Any]:
    """Admin form values. The client secret is never returned."""
    current = row or _blank_row(organization_id)
    slug = normalize_school_sso_slug(current.slug)
    origin = school_sso_public_origin(request_base)
    login_url = school_jump_url(origin, f"/sso/{slug}") if slug else ""
    callback_url = oauth_redirect_uri(origin, slug) if slug else ""
    return {
        "organization_id": int(organization_id),
        "enabled": bool(current.enabled),
        "locked": bool(getattr(org, "sso_locked", False)) if org is not None else False,
        "slug": slug,
        "authorize_url": (current.authorize_url or "").strip(),
        "token_url": (current.token_url or "").strip(),
        "userinfo_url": (current.userinfo_url or "").strip(),
        "client_id": (current.client_id or "").strip(),
        "client_secret_set": bool((current.client_secret or "").strip()),
        "scope": (current.scope or "").strip() or "openid profile",
        "jump_url": (current.jump_url or "").strip(),
        "login_url": login_url,
        "callback_url": callback_url,
    }


def _require_https(label: str, raw: str | None) -> str:
    """HTTPS URL or a validation error."""
    url = https_oauth_url(raw)
    if not url:
        raise SchoolSsoConfigError(f"{label}_invalid")
    return url


async def save_org_sso_config(
    db: AsyncSession,
    organization_id: int,
    payload: dict[str, Any],
) -> OrganizationSchoolSsoConfig:
    """Create or update one organization's school SSO client."""
    org = await db.get(Organization, int(organization_id))
    if org is None:
        raise SchoolSsoConfigError("org_not_found")
    org.sso_locked = bool(payload.get("locked"))
    row = await load_org_sso_row(db, organization_id)
    if row is None:
        row = OrganizationSchoolSsoConfig(organization_id=int(organization_id))
        db.add(row)

    enabled = bool(payload.get("enabled"))
    slug = normalize_school_sso_slug(str(payload.get("slug") or ""))
    if (enabled or str(payload.get("slug") or "").strip()) and not slug:
        raise SchoolSsoConfigError("slug_invalid")
    if slug:
        taken = await load_org_sso_row_by_slug(db, slug)
        if taken is not None and int(taken.organization_id) != int(organization_id):
            raise SchoolSsoConfigError("slug_taken")

    authorize_url = (payload.get("authorize_url") or "").strip()
    token_url = (payload.get("token_url") or "").strip()
    userinfo_url = (payload.get("userinfo_url") or "").strip()
    client_id = (payload.get("client_id") or "").strip()
    scope = (payload.get("scope") or "").strip() or "openid profile"
    jump_url = (payload.get("jump_url") or "").strip()
    if jump_url:
        jump_url = _require_https("jump_url", jump_url)
    secret_in = payload.get("client_secret")
    clear_secret = bool(payload.get("clear_client_secret"))

    if enabled:
        authorize_url = _require_https("authorize_url", authorize_url)
        token_url = _require_https("token_url", token_url)
        userinfo_url = _require_https("userinfo_url", userinfo_url)
        if not client_id:
            raise SchoolSsoConfigError("client_id_required")
        incoming_secret = (secret_in or "").strip() if isinstance(secret_in, str) else ""
        if clear_secret or (not incoming_secret and not (row.client_secret or "").strip()):
            raise SchoolSsoConfigError("client_secret_required")
    else:
        if authorize_url:
            authorize_url = _require_https("authorize_url", authorize_url)
        if token_url:
            token_url = _require_https("token_url", token_url)
        if userinfo_url:
            userinfo_url = _require_https("userinfo_url", userinfo_url)

    row.enabled = enabled
    row.slug = slug or None
    row.authorize_url = authorize_url or None
    row.token_url = token_url or None
    row.userinfo_url = userinfo_url or None
    row.client_id = client_id or None
    row.scope = scope
    row.jump_url = jump_url or None
    if clear_secret:
        row.client_secret = None
    elif isinstance(secret_in, str) and secret_in.strip():
        row.client_secret = secret_in.strip()
    try:
        await db.flush()
    except IntegrityError as exc:
        raise SchoolSsoConfigError("slug_taken") from exc
    return row
