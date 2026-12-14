"""
Apply Alipay agreement lifecycle async notifications.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Mapping

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from models.domain.markets import MarketSubscription
from services.markets.alipay_agreement_unsign import unsign_agreement
from services.markets.alipay_common import get_notify_str, utc_now_naive, verify_notify_app_id, verify_notify_seller_id
from services.markets.alipay_notify import verify_async_notify
from services.markets.alipay_settings import AlipayEnvConfig

logger = logging.getLogger(__name__)


async def apply_agreement_notify(
    session: AsyncSession,
    params: Mapping[str, Any],
    cfg: AlipayEnvConfig,
) -> str:
    """Bind or cancel an agreement. Only a paid trade grants access."""
    if not verify_async_notify(params, cfg.alipay_public_key):
        logger.warning("[Markets] Agreement notify rejected: bad signature")
        return "fail"
    if not verify_notify_app_id(params, cfg):
        logger.warning("[Markets] Agreement notify rejected: app_id mismatch")
        return "fail"
    if "seller_id" in params and not verify_notify_seller_id(params, cfg.seller_id):
        logger.warning("[Markets] Agreement notify rejected: seller_id mismatch")
        return "fail"

    notify_type = (get_notify_str(params, "notify_type") or "").lower()
    if notify_type not in ("dut_user_sign", "dut_user_unsign"):
        return "success"
    signing = notify_type == "dut_user_sign"
    status = (get_notify_str(params, "status") or "").upper()
    if signing and status and status != "NORMAL":
        return "success"

    external_agreement_no = get_notify_str(params, "external_agreement_no")
    agreement_no = get_notify_str(params, "agreement_no")
    if (
        (signing and (not external_agreement_no or not agreement_no))
        or (external_agreement_no and (len(external_agreement_no) > 64 or not external_agreement_no.strip()))
        or (agreement_no and (len(agreement_no) > 128 or not agreement_no.strip()))
    ):
        logger.warning("[Markets] Invalid agreement identifiers")
        return "fail"
    sub = await _lock_agreement(session, external_agreement_no, agreement_no)
    if sub is None:
        logger.warning("[Markets] Unknown or conflicting agreement identifiers")
        return "fail"

    needs_binding = agreement_no and not sub.alipay_agreement_id
    needs_cancellation = not signing and sub.status != "cancelled"
    if not needs_binding and not needs_cancellation:
        return "success"
    if signing and sub.status == "cancelled" and agreement_no:
        # The user cancelled a pending intent while the sign form was still open.
        # Close the remote mandate before acknowledging the late sign.
        try:
            await asyncio.to_thread(unsign_agreement, cfg=cfg, agreement_no=agreement_no)
        except RuntimeError:
            logger.warning("[Markets] Late sign unsign failed for subscription %s", sub.id)
            return "fail"

    if needs_cancellation:
        sub.status = "cancelled"
        sub.cancelled_at = utc_now_naive()
    if needs_binding:
        sub.alipay_agreement_id = agreement_no
    await session.commit()
    return "success"


async def _lock_agreement(
    session: AsyncSession, external_agreement_no: str | None, agreement_no: str | None
) -> MarketSubscription | None:
    """Lock both possible matches in a stable order; never rebind an identifier."""
    matches = []
    if external_agreement_no:
        matches.append(MarketSubscription.external_agreement_no == external_agreement_no)
    if agreement_no:
        matches.append(MarketSubscription.alipay_agreement_id == agreement_no)
    if not matches:
        return None
    rows = await session.scalars(
        select(MarketSubscription)
        .options(lazyload("*"))
        .where(or_(*matches))
        .order_by(MarketSubscription.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    subscriptions = rows.all()
    if len(subscriptions) != 1:
        return None
    sub = subscriptions[0]
    if external_agreement_no and external_agreement_no != sub.external_agreement_no:
        return None
    if agreement_no and sub.alipay_agreement_id and agreement_no != sub.alipay_agreement_id:
        return None
    return sub
