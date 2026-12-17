"""
Query Alipay trade status (``alipay.trade.query``) as page-pay fallback.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
from typing import Any

from alipay.aop.api.domain.AlipayTradeQueryModel import AlipayTradeQueryModel
from alipay.aop.api.exception.Exception import RequestException, ResponseException
from alipay.aop.api.request.AlipayTradeQueryRequest import AlipayTradeQueryRequest

from services.markets.alipay_client import apply_cert_sns, build_alipay_client
from services.markets.alipay_common import verify_notify_seller_id, yuan_str_to_minor
from services.markets.alipay_settings import AlipayEnvConfig

logger = logging.getLogger(__name__)

_PAID_TRADE_STATUSES = frozenset({"TRADE_SUCCESS", "TRADE_FINISHED"})
_PENDING_TRADE_STATUS = "WAIT_BUYER_PAY"
_CLOSED_TRADE_STATUS = "TRADE_CLOSED"
_NOT_EXIST_SUB_CODE = "ACQ.TRADE_NOT_EXIST"


def query_trade_by_out_trade_no(cfg: AlipayEnvConfig, out_trade_no: str) -> dict[str, Any] | None:
    """Return the signed query body for this order, or None on gateway failure.

    Alipay's trade.query contract echoes out_trade_no, not the seller PID.
    Check seller_id if supplied, but never substitute buyer_user_id for it.
    """
    model = AlipayTradeQueryModel()
    model.out_trade_no = out_trade_no
    request = AlipayTradeQueryRequest(biz_model=model)
    apply_cert_sns(request, cfg)
    try:
        raw = build_alipay_client(cfg).execute(request)
        body = json.loads(raw, parse_float=str)
    except (RequestException, ResponseException, OSError, ValueError, TypeError, RuntimeError) as exc:
        logger.warning("[Markets] Alipay trade.query failed: %s", type(exc).__name__)
        return None
    if not isinstance(body, dict):
        return None
    if str(body.get("code")) == "10000" and body.get("out_trade_no") != out_trade_no:
        logger.warning("[Markets] Alipay trade.query order mismatch")
        return None
    if not verify_notify_seller_id(body, cfg.seller_id):
        logger.warning("[Markets] Alipay trade.query merchant mismatch")
        return None
    return body


def alipay_trade_state(body: dict[str, Any] | None) -> str | None:
    """Map a trade.query body to waiting, pending, paid, closed, or failed.

    ``ACQ.TRADE_NOT_EXIST`` means the buyer has not scanned yet. That is waiting,
    not a failed payment. ``None`` means the gateway call itself failed.
    """
    if body is None:
        return None
    code = str(body.get("code", ""))
    trade_status = str(body.get("trade_status", ""))
    if code == "10000":
        if trade_status in _PAID_TRADE_STATUSES:
            return "paid"
        if trade_status == _PENDING_TRADE_STATUS:
            return "pending"
        if trade_status == _CLOSED_TRADE_STATUS:
            return "closed"
        return None
    if code == "40004" and str(body.get("sub_code", "")) == _NOT_EXIST_SUB_CODE:
        return "waiting"
    if body.get("sub_code") == "ACQ.SYSTEM_ERROR":
        return None
    if code == "40004":
        return "failed"
    return None


def query_paid_trade_fields(body: dict[str, Any]) -> tuple[str, str] | None:
    """Return ``(trade_no, total_amount)`` when query says the trade is paid."""
    if alipay_trade_state(body) != "paid":
        return None
    trade_no = body.get("trade_no")
    total_amount = str(body.get("total_amount") or "")
    if not isinstance(trade_no, str) or not trade_no.strip() or not yuan_str_to_minor(total_amount):
        return None
    return trade_no, total_amount
