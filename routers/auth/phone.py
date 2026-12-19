"""
Phone Number Change Endpoints
=============================

Phone number change endpoints with SMS verification:
- /phone/send-code - Send SMS verification code to new phone number
- /phone/change - Complete phone number change with SMS verification

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.domain.messages import Language, Messages
from models.requests.requests_auth import ChangePhoneRequest, SendChangePhoneSMSRequest
from services.auth.phone_uniqueness import other_user_id_with_phone
from services.auth.school_sso.identity import is_school_sso_phone
from services.auth.sms_middleware import SMSServiceError, get_sms_middleware
from services.auth.sms_service import (
    SMS_CODE_EXPIRY_MINUTES,
    SMS_MAX_ATTEMPTS_PER_PHONE,
    SMS_MAX_ATTEMPTS_WINDOW_HOURS,
    SMS_RESEND_INTERVAL_SECONDS,
)
from services.redis.cache.redis_user_cache import user_cache
from services.redis.rate_limiting.redis_rate_limiter import get_rate_limiter
from services.redis.redis_sms_storage import get_sms_storage
from utils.auth import get_current_user
from utils.auth.bayi_mode import is_bayi_sso_phone

from .captcha import verify_captcha_with_retry
from .dependencies import get_language_dependency
from .helpers import commit_user_with_retry

logger = logging.getLogger(__name__)

router = APIRouter()


def _reject_bayi_sso_phone_change(user: User, lang: Language) -> None:
    """The phone column is the school subject. Replacing it would split the account."""
    if is_bayi_sso_phone(user.phone) or is_school_sso_phone(user.phone):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=Messages.error("bayi_sso_phone_locked", lang),
        )


@router.post("/phone/send-code")
async def send_change_phone_code(
    request: SendChangePhoneSMSRequest,
    _http_request: Request,
    current_user: User = Depends(get_current_user),
    _db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
):
    """
    Send SMS verification code to new phone number for phone change

    Requires authentication. Sends a 6-digit verification code to the new phone number.

    Security:
    - Requires valid authentication
    - Captcha verification required (bot protection)

    Rate limiting:
    - 60 seconds cooldown between requests for same phone/purpose
    - Maximum 5 codes per hour per phone number
    """
    _reject_bayi_sso_phone_change(current_user, lang)
    new_phone = request.new_phone

    # Check if new phone is same as current phone
    if new_phone == current_user.phone:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=Messages.error("phone_same_as_current", lang),
        )

    if await other_user_id_with_phone(new_phone, int(current_user.id)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=Messages.error("phone_already_in_use", lang),
        )

    # Verify captcha first (anti-bot protection)
    captcha_valid, captcha_error = await verify_captcha_with_retry(request.captcha_id, request.captcha)
    if not captcha_valid:
        if captcha_error == "expired":
            error_msg = Messages.error("captcha_expired", lang)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error_msg)
        if captcha_error == "not_found":
            error_msg = Messages.error("captcha_not_found", lang)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error_msg)
        if captcha_error == "incorrect":
            error_msg = Messages.error("captcha_incorrect", lang)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error_msg)
        if captcha_error == "database_locked":
            error_msg = Messages.error("captcha_database_unavailable", lang)
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=error_msg)
        error_msg = Messages.error("captcha_verify_failed", lang)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error_msg)

    sms_middleware = get_sms_middleware()

    # Check if SMS service is available
    if not sms_middleware.is_available:
        error_msg = Messages.error("sms_service_not_configured", lang)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=error_msg)

    purpose = "change_phone"

    # Get Redis SMS storage and rate limiter
    sms_storage = get_sms_storage()
    rate_limiter = get_rate_limiter()

    # Check rate limiting: cooldown between requests (via Redis TTL)
    exists, remaining_ttl = await sms_storage.check_exists_and_get_ttl(new_phone, purpose)

    if exists and remaining_ttl > 0:
        total_ttl = SMS_CODE_EXPIRY_MINUTES * 60  # 300 seconds for 5 minutes
        code_age = total_ttl - remaining_ttl

        # Only block if code was sent within the cooldown period
        if code_age < SMS_RESEND_INTERVAL_SECONDS:
            wait_seconds = SMS_RESEND_INTERVAL_SECONDS - code_age
            if wait_seconds >= 60:
                wait_minutes = (wait_seconds // 60) + 1
                error_msg = Messages.error("sms_cooldown_minutes", lang, wait_minutes)
            else:
                error_msg = Messages.error("sms_cooldown_seconds", lang, wait_seconds)
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=error_msg)

    # Check rate limit within time window using Redis rate limiter
    allowed, window_count, _error_message = await rate_limiter.check_and_record(
        "sms",
        new_phone,
        SMS_MAX_ATTEMPTS_PER_PHONE,
        SMS_MAX_ATTEMPTS_WINDOW_HOURS * 3600,
    )

    if not allowed:
        error_msg = Messages.error("too_many_sms_requests", lang, window_count, SMS_MAX_ATTEMPTS_WINDOW_HOURS)
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=error_msg)

    # Generate verification code first
    code = sms_middleware.generate_code()

    # Store verification code in Redis BEFORE sending SMS
    ttl_seconds = SMS_CODE_EXPIRY_MINUTES * 60

    if not await sms_storage.store(new_phone, code, purpose, ttl_seconds):
        phone_masked = new_phone[:3] + "****" + new_phone[-4:]
        logger.error("Failed to store SMS code in Redis for %s", phone_masked)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=Messages.error("sms_service_temporarily_unavailable", lang),
        )

    # Now send the SMS with pre-generated code
    try:
        success, message, _ = await sms_middleware.send_verification_code(new_phone, purpose, code=code, lang=lang)
    except SMSServiceError as e:
        await sms_storage.remove(new_phone, purpose)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)) from e

    if not success:
        await sms_storage.remove(new_phone, purpose)
        if message and message != "SMS service not available":
            error_detail = message
        else:
            error_detail = Messages.error("sms_service_temporarily_unavailable", lang)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=error_detail)

    phone_masked = new_phone[:3] + "****" + new_phone[-4:]
    logger.info("SMS code sent to %s for phone change (user: %s)", phone_masked, current_user.id)

    return {
        "message": Messages.success("verification_code_sent", lang),
        "expires_in": SMS_CODE_EXPIRY_MINUTES * 60,  # in seconds
        "resend_after": SMS_RESEND_INTERVAL_SECONDS,  # in seconds
    }


@router.post("/phone/change")
async def change_phone(
    request: ChangePhoneRequest,
    _http_request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    lang: Language = Depends(get_language_dependency),
):
    """
    Complete phone number change with SMS verification

    Requires authentication and valid SMS verification code.
    Updates the user's phone number in the database.
    """
    _reject_bayi_sso_phone_change(current_user, lang)
    new_phone = request.new_phone
    sms_code = request.sms_code

    # Check if new phone is same as current phone
    if new_phone == current_user.phone:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=Messages.error("phone_same_as_current", lang),
        )

    if await other_user_id_with_phone(new_phone, int(current_user.id)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=Messages.error("phone_already_in_use", lang),
        )

    # Verify and consume SMS code
    sms_storage = get_sms_storage()
    purpose = "change_phone"

    if not await sms_storage.verify_and_remove(new_phone, sms_code, purpose):
        error_msg = Messages.error("sms_code_invalid", lang)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error_msg)

    # JWT-backed user is not on this request's AsyncSession; load a session-bound row
    # before mutating (commit_user_with_retry also merges defensively).
    user_in_session = await db.merge(current_user)
    old_phone = user_in_session.phone

    user_in_session.phone = new_phone

    await commit_user_with_retry(db, user_in_session, lang=lang)

    # Invalidate cache for both old and new phone (and email index if present)
    user_email = getattr(user_in_session, "email", None)
    await user_cache.invalidate(user_in_session.id, old_phone, user_email)
    await user_cache.invalidate(user_in_session.id, new_phone, user_email)

    # Re-cache user with new phone
    await user_cache.cache_user(user_in_session)

    old_phone_masked = old_phone[:3] + "****" + old_phone[-4:] if old_phone and len(old_phone) >= 7 else "****"
    new_phone_masked = new_phone[:3] + "****" + new_phone[-4:]
    logger.info(
        "Phone changed for user %s: %s -> %s",
        user_in_session.id,
        old_phone_masked,
        new_phone_masked,
    )

    return {
        "message": Messages.success("phone_changed_success", lang),
        "phone": new_phone,
    }
