"""
Session Management Endpoints
============================

Session management endpoints:
- /me - Get current user profile
- /logout - Logout user
- /session-status - Check session validity
- /refresh - Refresh access token using refresh token

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import hashlib
import logging
import time
from datetime import UTC, datetime
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models import Language, Messages, User, get_request_language
from models.requests.requests_auth import UpdateProfileNameRequest
from services.auth.school_sso.cookie import clear_school_sso_cookie
from services.auth.school_sso.display_name import is_placeholder_display_name
from services.auth.vpn_geo_enforcement import record_vpn_refresh_last_ip
from services.library.course_resource_handoff import revoke_course_sessions_for_user
from services.monitoring.module_activity import touch_signed_in_presence
from services.redis.cache.redis_org_cache import org_cache
from services.redis.cache.redis_user_cache import user_cache
from services.redis.rate_limiting.redis_rate_limiter import get_rate_limiter
from services.redis.redis_activity_tracker import get_activity_tracker
from services.redis.session.redis_session_manager import (
    get_refresh_token_manager,
    get_session_manager,
)
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS, REDIS_ERRORS
from utils.auth import (
    JWT_ALGORITHM,
    compute_device_hash,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    get_client_ip,
    get_current_user,
    get_jwt_secret,
    hash_refresh_token,
    is_https,
)
from utils.auth.mg_client import client_source_from_request
from utils.auth.request_helpers import CSRF_COOKIE_NAME

from .dependencies import get_language_dependency
from .helpers import auth_session_json_metadata, clear_auth_cookies, set_auth_cookies
from .session_kick import find_session_kick, kick_http_detail, refresh_kicked_response
from .session_user_payload import build_session_user_payload

_record_vpn_refresh_last_ip = record_vpn_refresh_last_ip

logger = logging.getLogger(__name__)

router = APIRouter()


# Shared limiter so login's clear_token_refresh_attempts hits this window.
_REFRESH_MAX_ATTEMPTS = 60
_REFRESH_WINDOW_SECONDS = 60


@router.post("/refresh")
async def refresh_token(request: Request, response: Response):
    """
    Refresh access token using refresh token from httpOnly cookie.

    Security measures:
    - Rate limited: 60 attempts per minute per IP (missing cookie does not count)
    - Device binding: Validates device fingerprint
    - Token rotation: Issues new refresh token on each refresh
    - Audit logging: All refresh events are logged

    Returns:
        New access token (also set in httpOnly cookie)
    """
    client_ip = get_client_ip(request)

    # DEBUG: Log refresh attempt entry point
    logger.info("[TokenAudit] /refresh called: ip=%s", client_ip)

    refresh_token_value = request.cookies.get("refresh_token")
    if not refresh_token_value:
        logger.info("[TokenAudit] Refresh FAILED - no refresh token cookie: ip=%s", client_ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No refresh token provided")

    is_allowed, count, _ = await get_rate_limiter().check_and_record(
        category="token_refresh",
        identifier=client_ip,
        max_attempts=_REFRESH_MAX_ATTEMPTS,
        window_seconds=_REFRESH_WINDOW_SECONDS,
    )

    if not is_allowed:
        logger.info(
            "[TokenAudit] Refresh FAILED - rate limited: ip=%s, attempts=%s",
            client_ip,
            count,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many refresh attempts. Please wait a moment.",
        )

    # Hash refresh token once (used for both reverse lookup and validation)
    refresh_manager = get_refresh_token_manager()
    old_token_hash = hash_refresh_token(refresh_token_value)

    # Prefer reverse lookup from refresh token (authoritative for reuse detection)
    user_id = await refresh_manager.find_user_id_from_token(old_token_hash)
    token_exp = 0

    access_token = request.cookies.get("access_token")
    if not user_id and access_token:
        try:
            payload = jwt.decode(
                access_token,
                get_jwt_secret(),
                algorithms=[JWT_ALGORITHM],
                options={"verify_exp": False},
            )
            user_id = int(payload.get("sub", 0)) or None
            token_exp = payload.get("exp", 0)
            if user_id:
                now = int(time.time())
                expired_ago = now - token_exp if token_exp > 0 else -1
                logger.info(
                    "[TokenAudit] Decoded access token: user=%s, exp=%s, expired_ago=%ss, ip=%s",
                    user_id,
                    token_exp,
                    expired_ago,
                    client_ip,
                )
        except JWTError as jwt_error:
            logger.info(
                "[TokenAudit] Refresh - invalid access token: ip=%s, error=%s",
                client_ip,
                jwt_error,
            )
            user_id = None

    if not user_id:
        logger.info(
            "[TokenAudit] Refresh FAILED - cannot determine user_id (refresh token not found): ip=%s",
            client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cannot determine user identity. Please log in again.",
        )

    current_device_hash = compute_device_hash(request)
    session_manager = get_session_manager()
    kick_notice = await find_session_kick(user_id, access_token, current_device_hash, session_manager)
    if kick_notice:
        return refresh_kicked_response(request, user_id, client_ip, kick_notice)

    # DEBUG: Log device fingerprint headers used for hash
    user_agent = request.headers.get("User-Agent", "")
    accept_language = request.headers.get("Accept-Language", "")
    accept_encoding = request.headers.get("Accept-Encoding", "")
    sec_ch_platform = request.headers.get("Sec-CH-UA-Platform", "")
    sec_ch_mobile = request.headers.get("Sec-CH-UA-Mobile", "")
    logger.debug(
        "[TokenAudit] Device fingerprint headers: user=%s, UA=%s..., lang=%s, encoding=%s, platform=%s, mobile=%s",
        user_id,
        user_agent[:50],
        accept_language[:20],
        accept_encoding[:20],
        sec_ch_platform,
        sec_ch_mobile,
    )

    logger.info(
        "[TokenAudit] Validating refresh token: user=%s, refresh_token=%s..., current_device=%s",
        user_id,
        old_token_hash[:8],
        current_device_hash,
    )

    is_valid, token_data, error_msg = await refresh_manager.validate_refresh_token(
        user_id=user_id,
        token_hash=old_token_hash,
        current_device_hash=current_device_hash,
        strict_device_check=True,
        current_user_agent=user_agent,
    )

    if not is_valid:
        stored_device = token_data.get("device_hash", "unknown") if token_data else "no_data"
        logger.info(
            "[TokenAudit] Refresh FAILED: user=%s, ip=%s, reason=%s, stored_device=%s, current_device=%s",
            user_id,
            client_ip,
            error_msg,
            stored_device,
            current_device_hash,
        )

        clear_auth_cookies(response, request)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error_msg or "Invalid refresh token",
        )

    # Get user from database/cache
    user = await user_cache.get_by_id(user_id)
    if not user:
        logger.warning(
            "[TokenAudit] Refresh failed - user not found: user=%s, ip=%s",
            user_id,
            client_ip,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    kick_notice = await find_session_kick(user_id, access_token, current_device_hash, session_manager)
    if kick_notice:
        return refresh_kicked_response(request, user_id, client_ip, kick_notice)

    # Create new access token
    new_access_token = create_access_token(user)

    # Store the new access session before rotating refresh. A concurrent sixth
    # login writes the device fence in the same Redis EVAL as eviction; if we
    # rotated first, the kicked device would mint a fresh refresh token.
    old_access_token = request.cookies.get("access_token")
    if old_access_token:
        await session_manager.delete_session(user_id, token=old_access_token)

    stored = await session_manager.store_session(
        user_id,
        new_access_token,
        device_hash=current_device_hash,
        reject_if_evicted=True,
    )
    if not stored:
        late_kick = await find_session_kick(user_id, access_token, current_device_hash, session_manager)
        if late_kick:
            return refresh_kicked_response(request, user_id, client_ip, late_kick)
        logger.error(
            "[TokenAudit] Refresh FAILED - could not store session: user=%s, ip=%s",
            user_id,
            client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session storage unavailable. Please try again or log in again.",
        )

    new_refresh_token, new_refresh_hash = create_refresh_token(user_id)
    user_agent = request.headers.get("User-Agent", "")
    rotated = await refresh_manager.rotate_refresh_token(
        user_id=user_id,
        old_token_hash=old_token_hash,
        new_token_hash=new_refresh_hash,
        ip_address=client_ip,
        user_agent=user_agent,
        device_hash=current_device_hash,
        reject_if_evicted=True,
    )
    if not rotated:
        late_kick = await find_session_kick(user_id, access_token, current_device_hash, session_manager)
        if late_kick:
            return refresh_kicked_response(request, user_id, client_ip, late_kick)
        logger.error(
            "[TokenAudit] Refresh FAILED - could not rotate refresh token: user=%s, ip=%s",
            user_id,
            client_ip,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session storage unavailable. Please try again or log in again.",
        )

    await _record_vpn_refresh_last_ip(user_id, request)

    # Set new cookies
    set_auth_cookies(
        response,
        new_access_token,
        new_refresh_token,
        request,
        device_hash=current_device_hash,
    )

    logger.info("[TokenAudit] Token refreshed: user=%s, ip=%s", user_id, client_ip)

    return {
        **auth_session_json_metadata(),
    }


@router.get("/me")
async def get_me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Get current authenticated user profile
    """
    try:
        await touch_signed_in_presence(user=current_user, request=request)
    except BACKGROUND_INFRA_ERRORS as presence_error:
        logger.debug("Signed-in presence touch failed: %s", presence_error)
    except REDIS_ERRORS as presence_error:
        logger.debug("Signed-in presence touch failed: %s", presence_error)
    try:
        # Get organization (use cache with database fallback)
        org = None
        try:
            if current_user.organization_id:
                org = await org_cache.get_by_id(current_user.organization_id)
        except BACKGROUND_INFRA_ERRORS as org_error:
            logger.warning("Error getting organization from cache: %s", org_error, exc_info=True)
            # Continue without org - not critical

        return await build_session_user_payload(db, current_user, org)
    except BACKGROUND_INFRA_ERRORS as me_error:
        logger.error("Error in /me endpoint: %s", me_error, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve user profile",
        ) from me_error


@router.patch("/profile")
async def patch_profile(
    body: UpdateProfileNameRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
):
    """
    Update the current user's display name (self-service).
    """
    result = await db.execute(select(User).where(User.id == current_user.id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=Messages.error("user_not_found", lang),
        )
    if is_placeholder_display_name(body.name, user.phone):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=Messages.error("display_name_placeholder", lang),
        )
    user.name = body.name
    try:
        await db.commit()
    except DATABASE_ERRORS as exc:
        await db.rollback()
        logger.error("[Auth] profile patch commit failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=Messages.error("profile_update_failed", lang),
        ) from exc

    try:
        await user_cache.invalidate(
            int(user.id), phone=str(user.phone) if user.phone else None, email=str(user.email) if user.email else None
        )
    except REDIS_ERRORS as inv_exc:
        logger.warning("[Auth] user cache invalidation after profile: %s", inv_exc)
    return {"ok": True, "name": user.name}


@router.get("/session-status")
async def get_session_status(
    request: Request,
    x_language: Optional[str] = Header(None, alias="X-Language"),
):
    """
    Check if current session is still valid or has been kicked off.

    Must not depend on get_current_user: a kicked access token is already
    Redis-invalid, so that dependency 401s before the kick notification can
    be read. The frontend then tries /refresh; if the old refresh token was
    not revoked, the old device steals the slot from the new login.

    Returns:
        - {"status": "active"} - Session is valid
        - {"status": "invalidated", "message": "...", "timestamp": "..."} - Session was invalidated
        - {"status": "unauthenticated"} - No access token cookie (not a device-limit kick)
    """
    accept_language = request.headers.get("Accept-Language", "")
    get_request_language(x_language, accept_language)
    client_ip = get_client_ip(request)

    token = None
    if request.cookies.get("access_token"):
        token = request.cookies.get("access_token")
    elif request.headers.get("Authorization"):
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]

    if not token:
        logger.info("[TokenAudit] Session status: unauthenticated (no token): ip=%s", client_ip)
        return {"status": "unauthenticated"}

    payload = decode_access_token(token)
    user_id_raw = payload.get("sub")
    user_id = 0
    if user_id_raw is not None:
        try:
            user_id = int(user_id_raw)
        except (TypeError, ValueError):
            user_id = 0
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )

    logger.debug("[TokenAudit] /session-status called: user=%s, ip=%s", user_id, client_ip)

    try:
        session_manager = get_session_manager()
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        notification = await session_manager.check_invalidation_notification(user_id, token_hash)
        if notification:
            await session_manager.clear_invalidation_notification(user_id, token_hash)
            kick_reason = str(notification.get("reason") or "max_devices_exceeded")
            logger.info(
                "[TokenAudit] Session status: INVALIDATED (%s): user=%s, notification_ip=%s",
                kick_reason,
                user_id,
                notification.get("ip_address", "unknown"),
            )
            return {
                "status": "invalidated",
                "reason": kick_reason,
                "message": kick_http_detail(kick_reason),
                "timestamp": notification.get("timestamp", datetime.now(tz=UTC).isoformat()),
                "ip_address": notification.get("ip_address", "unknown"),
            }

        device_hash = compute_device_hash(request)
        fence_reason = await session_manager.get_device_eviction_reason(user_id, device_hash)
        if fence_reason:
            logger.info(
                "[TokenAudit] Session status: INVALIDATED (device fence %s): user=%s",
                fence_reason,
                user_id,
            )
            return {
                "status": "invalidated",
                "reason": fence_reason,
                "message": kick_http_detail(fence_reason),
                "timestamp": datetime.now(tz=UTC).isoformat(),
                "ip_address": "unknown",
            }

        if await session_manager.is_session_valid(user_id, token):
            logger.debug(
                "[TokenAudit] Session status: ACTIVE: user=%s, token=%s...",
                user_id,
                token_hash[:8],
            )
            return {"status": "active"}
    except BACKGROUND_INFRA_ERRORS as status_error:
        logger.error("Error checking session status: %s", status_error, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session status unavailable",
        ) from status_error

    # Missing notification (TTL/lost): let the client try /refresh.
    # Kick-off revokes that refresh token so the old device cannot return.
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Session expired or invalidated. Please login again.",
    )


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    lang: Language = Depends(get_language_dependency),
):
    """
    Logout user - revokes both access token session and refresh token.

    Security:
    - Deletes access token session from Redis
    - Revokes refresh token (prevents future token refresh)
    - Clears both httpOnly cookies
    """
    client_ip = get_client_ip(request)
    logger.info("[TokenAudit] /logout called: user=%s, ip=%s", current_user.id, client_ip)

    # Delete access token session from Redis
    try:
        token = None
        if request.cookies.get("access_token"):
            token = request.cookies.get("access_token")
        elif request.headers.get("Authorization"):
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]

        session_manager = get_session_manager()
        token_hint = hashlib.sha256(token.encode("utf-8")).hexdigest()[:8] if token else "none"
        logger.info(
            "[TokenAudit] Logout deleting session: user=%s, token=%s...",
            current_user.id,
            token_hint,
        )
        await session_manager.delete_session(current_user.id, token=token)
    except BACKGROUND_INFRA_ERRORS as delete_error:
        logger.info(
            "[TokenAudit] Logout session delete failed: user=%s, error=%s",
            current_user.id,
            delete_error,
        )

    # Revoke refresh token
    try:
        refresh_token_value = request.cookies.get("refresh_token")
        if refresh_token_value:
            refresh_token_hash = hash_refresh_token(refresh_token_value)
            logger.info(
                "[TokenAudit] Logout revoking refresh token: user=%s, token=%s...",
                current_user.id,
                refresh_token_hash[:8],
            )
            refresh_manager = get_refresh_token_manager()
            await refresh_manager.revoke_refresh_token(
                user_id=current_user.id, token_hash=refresh_token_hash, reason="logout"
            )
        else:
            logger.info(
                "[TokenAudit] Logout: no refresh token cookie to revoke: user=%s",
                current_user.id,
            )
    except BACKGROUND_INFRA_ERRORS as revoke_error:
        logger.info(
            "[TokenAudit] Logout refresh token revoke failed: user=%s, error=%s",
            current_user.id,
            revoke_error,
        )

    try:
        await revoke_course_sessions_for_user(current_user.id)
    except BACKGROUND_INFRA_ERRORS as course_error:
        logger.info(
            "[TokenAudit] Logout course session revoke failed: user=%s, error=%s",
            current_user.id,
            course_error,
        )

    clear_auth_cookies(response, request)
    clear_school_sso_cookie(response, request)

    # Clear the double-submit CSRF cookie so no stale token lingers post-logout
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        samesite="strict",
        secure=is_https(request),
    )

    # Greppable line only — Redis logout is recorded inside end_session
    client = client_source_from_request(request) or "-"
    org = getattr(current_user, "organization_id", None)
    logger.info(
        "[UserActivity] user=%s action=logout module=auth client=%s org=%s detail=logout",
        current_user.id,
        client,
        org if org is not None else "-",
    )

    # End user sessions in activity tracker
    try:
        tracker = get_activity_tracker()
        await tracker.end_session(user_id=current_user.id)
    except BACKGROUND_INFRA_ERRORS as tracker_error:
        logger.debug("Failed to end user session on logout: %s", tracker_error)

    logger.info(
        "[TokenAudit] Logout: user=%s, phone=%s, ip=%s",
        current_user.id,
        current_user.phone,
        client_ip,
    )

    return {"message": Messages.success("logged_out", lang)}
