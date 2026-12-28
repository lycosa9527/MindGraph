"""Use application defaults when creating the Showcase smoke-test identity."""

from sqlalchemy import select

from models.domain.auth import Organization, User
from utils.db.session_open import system_rls_session

SMOKE_PHONE = "19900000661"
_ORG_CODE = "showcase-cos-smoke"
_NAME = "Showcase COS Smoke"


async def ensure_smoke_identity() -> tuple[int, int]:
    """Reuse the same test account across smoke runs, independent of its database ID."""
    async with system_rls_session() as session:
        org_id = await session.scalar(select(Organization.id).where(Organization.code == _ORG_CODE))
        if org_id is None:
            organization = Organization(code=_ORG_CODE, name=_NAME, school_tier="trial")
            session.add(organization)
            await session.flush()
            org_id = organization.id

        user_id = await session.scalar(select(User.id).where(User.phone == SMOKE_PHONE))
        if user_id is None:
            user = User(
                phone=SMOKE_PHONE,
                name=_NAME,
                password_hash="smoke-hash",
                login_password_set=False,
                organization_id=org_id,
                role="teacher",
            )
            session.add(user)
            await session.flush()
            user_id = user.id
        await session.commit()
        return user_id, org_id
