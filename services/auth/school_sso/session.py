"""Issue a MindGraph session after a school adapter authenticates the visitor."""

from __future__ import annotations

import logging

from fastapi import Request, Response
from sqlalchemy import select

from models.domain.auth import Organization, User
from models.domain.school_sso import SchoolSsoIdentity
from routers.auth.helpers import issue_access_token_with_vpn_geo, issue_new_auth_cookies
from services.auth.school_sso.cookie import SchoolResume, set_school_sso_cookie
from services.auth.school_sso.identity import oauth_identity_key, provision_school_sso_user
from services.auth.school_sso.oauth_config import oauth_settings_ready
from services.auth.school_sso.org_config import load_org_sso_row, school_org_available, settings_from_org_row
from services.auth.school_sso.registry import get_school_sso_adapter
from services.auth.school_sso.types import SchoolSsoProfile
from services.redis.session.redis_session_manager import get_refresh_token_manager, get_session_manager
from utils.auth import assign_device_id, create_refresh_token, get_client_ip
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)


async def issue_school_sso_session(
    response: Response,
    request: Request,
    user: User,
    school: str,
    *,
    resume_device: str | None = None,
) -> None:
    """Only fresh authorization may replace sessions and extend remembered login."""
    client_ip = get_client_ip(request)
    session_manager = get_session_manager()
    resuming = resume_device is not None
    if not resuming and not await session_manager.invalidate_user_sessions(user.id, ip_address=client_ip):
        raise RuntimeError("school_session_replacement_failed")
    jwt_token = await issue_access_token_with_vpn_geo(user, request)
    device_hash = resume_device or assign_device_id(request)
    stored = await session_manager.store_session(
        user.id, jwt_token, device_hash=device_hash, reject_if_evicted=resuming
    )
    if not stored:
        raise RuntimeError("school_session_not_stored")
    refresh_token_value, refresh_token_hash = create_refresh_token(user.id)
    refresh_stored = await get_refresh_token_manager().store_refresh_token(
        user_id=user.id,
        token_hash=refresh_token_hash,
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent", ""),
        device_hash=device_hash,
        reject_if_evicted=resuming,
    )
    if not refresh_stored:
        await session_manager.delete_session(user.id, token=jwt_token)
        raise RuntimeError("school_refresh_not_stored")
    await issue_new_auth_cookies(
        response,
        jwt_token,
        refresh_token_value,
        request,
        device_hash=device_hash,
    )
    if not resuming:
        set_school_sso_cookie(response, request, user.id, school, device_hash)
    logger.info("School SSO session issued user=%s school=%s", user.id, school)


async def login_with_school_profile(
    response: Response,
    request: Request,
    profile: SchoolSsoProfile,
) -> User | None:
    """Provision the local account and open a browser session."""
    async with system_rls_session() as db:
        user = await provision_school_sso_user(db, profile)
        if user is None:
            return None
        db.expunge(user)
    await issue_school_sso_session(response, request, user, profile.school)
    return user


async def resume_school_sso_user(resume: SchoolResume) -> User | None:
    """Recheck enrollment, organization and current school configuration."""
    if await get_session_manager().is_device_evicted(resume.user_id, resume.device_id):
        return None
    async with system_rls_session() as db:
        user = await db.get(User, resume.user_id)
        if user is None or user.organization_id is None:
            return None
        org = await db.get(Organization, user.organization_id)
        if org is None or not school_org_available(org):
            return None
        adapter = get_school_sso_adapter(resume.school)
        if adapter:
            if not adapter.ready() or not adapter.matches_org(org):
                return None
            provider = adapter.slug
        else:
            row = await load_org_sso_row(db, org.id)
            settings = settings_from_org_row(row, org) if row else None
            if settings is None or settings.slug != resume.school or not oauth_settings_ready(settings):
                return None
            provider = oauth_identity_key(org.id)
        binding = await db.scalar(
            select(SchoolSsoIdentity.id).where(
                SchoolSsoIdentity.user_id == user.id,
                SchoolSsoIdentity.organization_id == org.id,
                SchoolSsoIdentity.school == provider,
            )
        )
        if binding is None:
            return None
        db.expunge(user)
        return user
