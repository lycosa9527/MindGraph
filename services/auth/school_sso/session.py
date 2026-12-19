"""Issue a MindGraph session after a school adapter authenticates the visitor."""

from __future__ import annotations

import logging

from fastapi import Request, Response
from sqlalchemy import select

from models.domain.auth import User
from routers.auth.helpers import issue_access_token_with_vpn_geo, issue_new_auth_cookies
from services.auth.school_sso.cookie import set_school_sso_cookie
from services.auth.school_sso.identity import provision_school_sso_user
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
) -> None:
    """Write JWT cookies plus the longer-lived school resume cookie."""
    client_ip = get_client_ip(request)
    session_manager = get_session_manager()
    old_token_hash = await session_manager.get_session_token(user.id)
    await session_manager.invalidate_user_sessions(
        user.id,
        old_token_hash=old_token_hash,
        ip_address=client_ip,
    )
    jwt_token = await issue_access_token_with_vpn_geo(user, request)
    device_hash = assign_device_id(request)
    await session_manager.store_session(user.id, jwt_token, device_hash=device_hash)
    refresh_token_value, refresh_token_hash = create_refresh_token(user.id)
    await get_refresh_token_manager().store_refresh_token(
        user_id=user.id,
        token_hash=refresh_token_hash,
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent", ""),
        device_hash=device_hash,
    )
    await issue_new_auth_cookies(
        response,
        jwt_token,
        refresh_token_value,
        request,
        device_hash=device_hash,
    )
    set_school_sso_cookie(response, request, int(user.id), school)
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
        user_id = int(user.id)
    async with system_rls_session() as db:
        result = await db.execute(select(User).where(User.id == user_id))
        fresh = result.scalar_one_or_none()
    if fresh is None:
        return None
    await issue_school_sso_session(response, request, fresh, profile.school)
    return fresh


async def resume_school_sso_user(user_id: int) -> User | None:
    """Load the account named by a valid resume cookie."""
    async with system_rls_session() as db:
        result = await db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()
