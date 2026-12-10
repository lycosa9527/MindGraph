"""Redeem one-time thinking-coin coupon codes into persistent balance.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import re
import secrets
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.thinking_coin import ThinkingCoinCoupon
from services.auth.thinking_coin.wallet_service import credit_wallet
from utils.auth.thinking_coin_config import LEDGER_COUPON_REDEEM
from utils.db.rls_context import RlsContext, rls_async_session

logger = logging.getLogger(__name__)

LEDGER_REF_TYPE: Final[str] = "coupon"
CODE_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
STATUS_UNUSED: Final[str] = "unused"
STATUS_REDEEMED: Final[str] = "redeemed"
STATUS_VOID: Final[str] = "void"
_INVISIBLE_CHARS: Final[re.Pattern[str]] = re.compile(r"[\u200b-\u200d\ufeff\u00a0]")


class CouponRedeemError(ValueError):
    """User-facing coupon redeem failure with a stable error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def normalize_coupon_code(raw: str) -> str:
    """Strip invisible chars / spaces and upper-case a coupon code for lookup."""
    cleaned = _INVISIBLE_CHARS.sub("", raw).replace(" ", "").replace("\t", "").replace("\n", "")
    return cleaned.strip().upper()


_CODE_ALPHABET: Final[str] = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_coupon_code() -> str:
    """Return a new unused-looking code (MG + 8 unambiguous characters)."""
    body = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
    return f"MG{body}"


def validate_coupon_code_shape(code: str) -> str:
    """Return a normalized code or raise CouponRedeemError."""
    normalized = normalize_coupon_code(code)
    if not CODE_PATTERN.fullmatch(normalized):
        raise CouponRedeemError("invalid")
    return normalized


async def _load_redeemable_coupon(
    session: AsyncSession,
    *,
    code: str,
    for_update: bool,
) -> ThinkingCoinCoupon:
    """Return an unused, unexpired coupon or raise CouponRedeemError."""
    normalized = validate_coupon_code_shape(code)
    stmt = select(ThinkingCoinCoupon).where(ThinkingCoinCoupon.code == normalized)
    if for_update:
        stmt = stmt.with_for_update()
    result = await session.execute(stmt)
    coupon = result.scalar_one_or_none()
    if coupon is None:
        logger.info("[ThinkingCoin] Coupon lookup miss code=%s", normalized)
        raise CouponRedeemError("invalid")
    if coupon.status == STATUS_VOID:
        raise CouponRedeemError("void")
    if coupon.status == STATUS_REDEEMED or coupon.redeemed_by_user_id is not None:
        raise CouponRedeemError("used")
    if coupon.status != STATUS_UNUSED:
        raise CouponRedeemError("invalid")
    if coupon.expires_at is not None:
        expires = coupon.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if expires <= datetime.now(UTC):
            raise CouponRedeemError("expired")
    if int(coupon.coins) <= 0:
        raise CouponRedeemError("invalid")
    return coupon


async def preview_coupon(*, code: str) -> ThinkingCoinCoupon:
    """Validate a code without redeeming. Used to show the gift card first.

    Opens a system-RLS session so buyer tenant policies cannot hide coupon rows.
    """
    async with rls_async_session(RlsContext.system_bootstrap()) as session:
        return await _load_redeemable_coupon(session, code=code, for_update=False)


async def redeem_coupon(*, user_id: int, code: str) -> int:
    """Mark a coupon redeemed and credit persistent coins. Returns credited amount.

    Uses a system-RLS session for both the coupon row and the wallet credit.
    """
    async with rls_async_session(RlsContext.system_bootstrap()) as session:
        coupon = await _load_redeemable_coupon(session, code=code, for_update=True)
        coins = int(coupon.coins)

        coupon.status = STATUS_REDEEMED
        coupon.redeemed_by_user_id = int(user_id)
        coupon.redeemed_at = datetime.now(UTC)

        await credit_wallet(
            session,
            int(user_id),
            coins,
            LEDGER_COUPON_REDEEM,
            ref_type=LEDGER_REF_TYPE,
            ref_id=str(coupon.id),
            daily=False,
        )
        await session.commit()
        logger.info(
            "[ThinkingCoin] Coupon redeemed user_id=%s coupon_id=%s coins=%s",
            user_id,
            coupon.id,
            coins,
        )
        return coins
