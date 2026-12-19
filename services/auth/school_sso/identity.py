"""Find or create the local account for a school-platform subject."""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import UTC, datetime
from typing import Optional, cast

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Organization, User
from models.domain.school_sso import SchoolSsoIdentity
from services.auth.school_sso.registry import get_school_sso_adapter
from services.auth.school_sso.types import SchoolSsoProfile
from services.redis.cache.redis_org_cache import org_cache
from services.redis.cache.redis_user_cache import user_cache
from services.utils.error_types import DATABASE_ERRORS, REDIS_ERRORS
from utils.auth import hash_password
from utils.auth.org_subscription import is_org_subscription_expired
from utils.invitations import generate_invitation_code

logger = logging.getLogger(__name__)

_PHONE_MAX = 64


def school_sso_phone(school: str, subject: str) -> str:
    """Stable synthetic phone that satisfies the users phone-or-email check."""
    raw = f"sso.{school}.{subject.strip()}"
    if len(raw) <= _PHONE_MAX:
        return raw
    digest = hashlib.sha256(f"{school}:{subject.strip()}".encode("utf-8")).hexdigest()
    prefix = f"sso.{school}."
    return f"{prefix}{digest[: _PHONE_MAX - len(prefix)]}"


def is_school_sso_phone(phone: str | None) -> bool:
    """True when the phone column holds a school-portal synthetic id."""
    return (phone or "").strip().startswith("sso.")


async def _resolve_org(db: AsyncSession, profile: SchoolSsoProfile) -> Optional[Organization]:
    """Load the school org by id or code, creating the code row when missing."""
    org: Optional[Organization] = None
    if profile.org_id is not None:
        result = await db.execute(select(Organization).where(Organization.id == profile.org_id))
        org = result.scalar_one_or_none()
        if org is None:
            logger.error("School SSO: organization id %s not found for %s", profile.org_id, profile.school)
        return org

    result = await db.execute(select(Organization).where(Organization.code == profile.org_code))
    org = result.scalar_one_or_none()
    if org is not None:
        return org

    try:
        org = Organization(
            code=profile.org_code,
            name=profile.org_name,
            display_name=profile.org_name,
            invitation_code=generate_invitation_code(),
            created_at=datetime.now(UTC),
        )
        db.add(org)
        await db.commit()
        await db.refresh(org)
        logger.info("Created school SSO organization: %s", profile.org_code)
        try:
            await org_cache.cache_org(org)
        except REDIS_ERRORS as cache_err:
            logger.debug("Failed to cache school SSO org: %s", cache_err)
        return org
    except IntegrityError:
        await db.rollback()
        result = await db.execute(select(Organization).where(Organization.code == profile.org_code))
        return result.scalar_one_or_none()
    except DATABASE_ERRORS:
        await db.rollback()
        raise


async def provision_school_sso_user(db: AsyncSession, profile: SchoolSsoProfile) -> Optional[User]:
    """Return the local user for this school subject, creating org and account as needed."""
    org = await _resolve_org(db, profile)
    if org is None:
        return None
    if not cast(bool, getattr(org, "is_active", True)):
        logger.warning("School SSO blocked: organization %s is locked", org.code)
        return None
    if is_org_subscription_expired(org):
        logger.warning("School SSO blocked: organization %s subscription expired", org.code)
        return None

    identity_result = await db.execute(
        select(SchoolSsoIdentity).where(
            SchoolSsoIdentity.school == profile.school,
            SchoolSsoIdentity.subject == profile.subject,
        )
    )
    identity = identity_result.scalar_one_or_none()
    user: Optional[User] = None
    if identity is not None:
        user_result = await db.execute(select(User).where(User.id == identity.user_id))
        user = user_result.scalar_one_or_none()

    if user is None:
        adapter = get_school_sso_adapter(profile.school)
        if adapter is not None and adapter.find_legacy_user is not None:
            user = await adapter.find_legacy_user(db, profile.subject)

    phone = school_sso_phone(profile.school, profile.subject)
    if user is None:
        phone_result = await db.execute(select(User).where(User.phone == phone))
        user = phone_result.scalar_one_or_none()

    display_name = (profile.display_name or "").strip() or profile.org_name
    if user is None:
        try:
            user = User(
                phone=phone,
                password_hash=hash_password(secrets.token_urlsafe(32)),
                name=display_name[:100],
                organization_id=org.id,
                created_at=datetime.now(UTC),
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
            logger.info("Created school SSO user school=%s subject=%s", profile.school, profile.subject)
            try:
                await user_cache.cache_user(user)
            except REDIS_ERRORS as cache_err:
                logger.warning("Failed to cache school SSO user: %s", cache_err)
        except IntegrityError:
            await db.rollback()
            phone_result = await db.execute(select(User).where(User.phone == phone))
            user = phone_result.scalar_one_or_none()
            if user is None:
                logger.error("School SSO: could not create or reuse subject %s", profile.subject)
                return None
        except DATABASE_ERRORS:
            await db.rollback()
            raise
    elif display_name and (not (user.name or "").strip() or user.name == profile.org_name):
        user.name = display_name[:100]

    if identity is None:
        identity = SchoolSsoIdentity(
            school=profile.school,
            subject=profile.subject,
            user_id=int(user.id),
            organization_id=int(org.id),
            display_name=display_name[:100] if display_name else None,
            last_login_at=datetime.now(UTC),
        )
        db.add(identity)
    else:
        identity.last_login_at = datetime.now(UTC)
        if display_name:
            identity.display_name = display_name[:100]
    try:
        await db.commit()
        await db.refresh(user)
    except IntegrityError:
        await db.rollback()
        identity_result = await db.execute(
            select(SchoolSsoIdentity).where(
                SchoolSsoIdentity.school == profile.school,
                SchoolSsoIdentity.subject == profile.subject,
            )
        )
        identity = identity_result.scalar_one_or_none()
        if identity is None:
            logger.error("School SSO: identity race lost for %s/%s", profile.school, profile.subject)
            return None
        user_result = await db.execute(select(User).where(User.id == identity.user_id))
        user = user_result.scalar_one_or_none()
    return user
