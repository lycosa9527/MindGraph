"""Bayi / 小致 encrypted-token adapter for the school SSO portal."""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Organization, User
from models.domain.school_sso import SCHOOL_SSO_BAYI
from services.auth.school_sso.types import SchoolSsoAdapter, SchoolSsoProfile
from services.redis.redis_bayi_token import get_bayi_token_tracker
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.auth.bayi_mode import (
    canonical_bayi_subject,
    decrypt_bayi_token,
    is_bayi_sso_phone,
    validate_bayi_token_body,
)
from utils.auth.config import (
    BAYI_DECRYPTION_KEY,
    BAYI_DEFAULT_ORG_CODE,
    BAYI_DEFAULT_ORG_ID,
    BAYI_SSO_DEFAULT_DISPLAY_NAME,
)

logger = logging.getLogger(__name__)

BAYI_ORG_DISPLAY_NAME = "北京八一学校"


def bayi_org_matches(org: Organization) -> bool:
    """Use the same organization selection for resume as for the original jump."""
    if BAYI_DEFAULT_ORG_ID is not None:
        return org.id == BAYI_DEFAULT_ORG_ID
    return org.code == BAYI_DEFAULT_ORG_CODE


def bayi_adapter_ready() -> bool:
    """True when the 小致 decryption key is present and not a placeholder."""
    key = (BAYI_DECRYPTION_KEY or "").strip()
    if not key:
        return False
    return not key.upper().startswith("CHANGE-ME")


async def resolve_bayi_profile(token: str, client_ip: str) -> SchoolSsoProfile | None:
    """Decrypt and validate a Bayi jump token, including replay protection."""
    if not bayi_adapter_ready():
        logger.warning("Bayi school SSO is not configured")
        return None
    tracker = get_bayi_token_tracker()
    try:
        allowed, attempt_count, _ = await tracker.check_rate_limit(client_ip)
        if not allowed:
            logger.warning("Bayi school SSO rate limit exceeded for IP %s: %s", client_ip, attempt_count)
            return None
        if await tracker.is_token_used(token):
            logger.warning("Bayi school SSO replay detected for IP %s", client_ip)
            return None
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("Bayi school SSO tracker check failed: %s", exc)
        return None

    try:
        body = decrypt_bayi_token(token, BAYI_DECRYPTION_KEY)
    except ValueError as exc:
        logger.warning("Bayi school SSO decrypt failed: %s", exc)
        return None
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("Bayi school SSO decrypt error: %s", exc)
        return None

    if not validate_bayi_token_body(body):
        logger.warning("Bayi school SSO token body rejected")
        return None

    try:
        claimed = await tracker.claim_token_once(token)
        if not claimed:
            logger.warning("Bayi school SSO token already claimed for IP %s", client_ip)
            return None
        await tracker.clear_rate_limit(client_ip)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("Bayi school SSO token claim failed: %s", exc)
        return None

    subject = canonical_bayi_subject(body.get("userId"))
    if not subject or len(subject) > 128:
        return None
    raw_name = body.get("name") or body.get("userName") or body.get("displayName")
    display_name = str(raw_name).strip() if raw_name is not None else ""
    if not display_name:
        display_name = BAYI_SSO_DEFAULT_DISPLAY_NAME
    return SchoolSsoProfile(
        school=SCHOOL_SSO_BAYI,
        subject=subject,
        display_name=display_name[:100],
        org_code=BAYI_DEFAULT_ORG_CODE,
        org_name=BAYI_ORG_DISPLAY_NAME,
        org_id=BAYI_DEFAULT_ORG_ID,
    )


async def find_legacy_bayi_user(db: AsyncSession, subject: str) -> User | None:
    """Reuse a dedicated Bayi-host account whose phone column stores the vendor userId."""
    phone = canonical_bayi_subject(subject)
    result = await db.execute(select(User).where(User.phone == phone))
    user = result.scalar_one_or_none()
    if user is not None:
        return user
    folded = await db.execute(select(User).where(func.lower(User.phone) == phone.lower()))
    matches = list(folded.scalars().all())
    if len(matches) == 1:
        return matches[0]
    return None


BAYI_ADAPTER = SchoolSsoAdapter(
    slug=SCHOOL_SSO_BAYI,
    name_key="auth.schoolSso.bayiName",
    pick_toast_key="auth.schoolSso.bayiDingTalkHint",
    pick_hint_key="auth.schoolSso.bayiDingTalkHint",
    ready=bayi_adapter_ready,
    resolve=resolve_bayi_profile,
    matches_org=bayi_org_matches,
    jump_aliases=("loginByXz",),
    find_legacy_user=find_legacy_bayi_user,
    is_legacy_phone=is_bayi_sso_phone,
    prompt_missing_name=True,
    placeholder_display_name=BAYI_SSO_DEFAULT_DISPLAY_NAME,
)
