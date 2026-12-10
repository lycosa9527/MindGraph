"""Best-effort referral credit after a new account is committed."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from services.auth.thinking_coin.referral_earn import try_referral_earn
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS

logger = logging.getLogger(__name__)


async def credit_referrer_after_signup(
    db: AsyncSession,
    referrer_user_id: int | None,
    new_user_id: int,
) -> None:
    """Credit the inviter. Registration still succeeds when this fails."""
    if referrer_user_id is None:
        return
    try:
        await try_referral_earn(db, int(referrer_user_id), int(new_user_id))
        await db.commit()
    except (*DATABASE_ERRORS, *BACKGROUND_INFRA_ERRORS) as exc:
        await db.rollback()
        logger.warning("[ThinkingCoin] referral credit failed for user %s: %s", new_user_id, exc)
