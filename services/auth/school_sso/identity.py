"""Find or create the local account for a school-platform subject."""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import UTC, datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Organization, User
from models.domain.school_sso import SchoolSsoIdentity
from services.auth.school_sso.org_config import school_org_available
from services.auth.school_sso.registry import get_school_sso_adapter, school_sso_slugs
from services.auth.school_sso.types import SchoolSsoProfile
from services.redis.cache.redis_org_cache import org_cache
from services.redis.cache.redis_user_cache import user_cache
from services.utils.error_types import DATABASE_ERRORS, REDIS_ERRORS
from utils.auth import hash_password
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


def oauth_identity_key(org_id: int) -> str:
    """One OAuth registration per organization; '_' cannot occur in a public slug."""
    return f"org_{org_id}"


async def _bind_user(
    db: AsyncSession, profile: SchoolSsoProfile, org_id: int, identity: SchoolSsoIdentity | None
) -> User | None:
    """Persist the user and binding together. A phone alone is not an OAuth identity."""
    adapter = get_school_sso_adapter(profile.school)
    provider = adapter.slug if adapter else oauth_identity_key(org_id)
    display_name = (profile.display_name.strip() or profile.org_name)[:100]
    user = None
    if identity is not None:
        user = await db.get(User, identity.user_id)
        if user is None:
            return None
    elif adapter and adapter.find_legacy_user:
        user = await adapter.find_legacy_user(db, profile.subject)
    if user is None:
        user = User(
            phone=school_sso_phone(provider, profile.subject),
            password_hash=hash_password(secrets.token_urlsafe(32)),
            name=display_name,
            organization_id=org_id,
        )
        db.add(user)
        await db.flush()
    elif user.organization_id != org_id:
        logger.warning("School SSO organization mismatch for user=%s", user.id)
        return None
    elif not (user.name or "").strip() or user.name == profile.org_name:
        user.name = display_name

    if identity is None:
        identity = SchoolSsoIdentity(subject=profile.subject, user_id=user.id, organization_id=org_id)
        db.add(identity)
    identity.school = provider
    identity.last_login_at = datetime.now(UTC)
    identity.display_name = display_name
    await db.commit()
    await db.refresh(user)
    return user


async def provision_school_sso_user(db: AsyncSession, profile: SchoolSsoProfile) -> User | None:
    """Upgrade a unique legacy slug binding in place, never merge ambiguous accounts."""
    org = await _resolve_org(db, profile)
    if org is None or not school_org_available(org):
        return None
    org_id = org.id
    query = select(SchoolSsoIdentity).where(
        SchoolSsoIdentity.organization_id == org_id,
        SchoolSsoIdentity.subject == profile.subject,
    )
    if profile.school in school_sso_slugs():
        query = query.where(SchoolSsoIdentity.school == profile.school)
    else:
        # All pre-migration OAuth rows used the editable slug, including yannan.
        query = query.where(SchoolSsoIdentity.school.not_in(school_sso_slugs()))
    matches = (await db.scalars(query.limit(2))).all()
    if len(matches) > 1:
        logger.error("Ambiguous school SSO identities for organization=%s", org_id)
        return None
    try:
        user = await _bind_user(db, profile, org_id, matches[0] if matches else None)
    except IntegrityError:
        await db.rollback()
        # Concurrent first login: only the committed binding can identify the winner.
        winner = (await db.scalars(query)).one_or_none()
        if winner is None:
            return None
        user = await db.get(User, winner.user_id)
        return user if user and user.organization_id == org_id else None
    if user is not None:
        try:
            await user_cache.cache_user(user)
        except REDIS_ERRORS as cache_err:
            logger.warning("Failed to cache school SSO user: %s", cache_err)
    return user
