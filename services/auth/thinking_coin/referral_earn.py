"""Credit the inviter when a referred user finishes registration."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Organization, User
from models.domain.thinking_coin import ThinkingCoinLedger
from services.auth.thinking_coin.daily_cap import daily_earn_cap_blocks
from services.auth.thinking_coin.dates import beijing_month_utc_bounds
from services.auth.thinking_coin.eligibility import user_eligible_for_thinking_coins
from services.auth.thinking_coin.task_registry import load_active_tasks
from services.auth.thinking_coin.wallet_service import credit_wallet
from utils.auth.thinking_coin_config import (
    LEDGER_REFERRAL,
    SLUG_REFERRAL,
    feature_thinking_coins_enabled,
)

_REF_TYPE = "referral_user"


async def try_referral_earn(
    db: AsyncSession,
    inviter_id: int,
    new_user_id: int,
) -> tuple[int, str | None]:
    """Credit referral_register once per new user, up to the task monthly cap."""
    if not feature_thinking_coins_enabled():
        return 0, None
    if inviter_id <= 0 or new_user_id <= 0 or inviter_id == new_user_id:
        return 0, None

    already = (
        await db.execute(
            select(ThinkingCoinLedger.id).where(
                ThinkingCoinLedger.user_id == inviter_id,
                ThinkingCoinLedger.reason == LEDGER_REFERRAL,
                ThinkingCoinLedger.ref_type == _REF_TYPE,
                ThinkingCoinLedger.ref_id == str(new_user_id),
            )
        )
    ).scalar_one_or_none()
    if already is not None:
        return 0, SLUG_REFERRAL

    inviter = (await db.execute(select(User).where(User.id == inviter_id))).scalar_one_or_none()
    if inviter is None:
        return 0, None
    org = None
    if inviter.organization_id is not None:
        org = (
            await db.execute(select(Organization).where(Organization.id == inviter.organization_id))
        ).scalar_one_or_none()
    if not user_eligible_for_thinking_coins(inviter, org):
        return 0, None

    tasks = await load_active_tasks(db)
    task = next((row for row in tasks if row.slug == SLUG_REFERRAL and row.is_active), None)
    if task is None:
        return 0, None

    if task.monthly_cap is not None:
        month_start, month_end = beijing_month_utc_bounds()
        used = (
            await db.execute(
                select(func.count())
                .select_from(ThinkingCoinLedger)
                .where(
                    ThinkingCoinLedger.user_id == inviter_id,
                    ThinkingCoinLedger.reason == LEDGER_REFERRAL,
                    ThinkingCoinLedger.delta > 0,
                    ThinkingCoinLedger.created_at >= month_start,
                    ThinkingCoinLedger.created_at < month_end,
                )
            )
        ).scalar_one()
        if int(used) >= int(task.monthly_cap):
            return 0, task.slug

    amount = int(task.reward_amount)
    if await daily_earn_cap_blocks(db, inviter_id, amount):
        return 0, task.slug

    await credit_wallet(
        db,
        inviter_id,
        amount,
        LEDGER_REFERRAL,
        ref_type=_REF_TYPE,
        ref_id=str(new_user_id),
    )
    return amount, task.slug
