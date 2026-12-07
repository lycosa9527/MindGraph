"""Create an Alipay QR code for a thinking-coin top-up (当面付 precreate).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
from typing import Any, Final

from alipay.aop.api.domain.AlipayTradePrecreateModel import AlipayTradePrecreateModel
from alipay.aop.api.exception.Exception import RequestException, ResponseException
from alipay.aop.api.request.AlipayTradePrecreateRequest import AlipayTradePrecreateRequest

from services.markets.alipay_client import apply_cert_sns, build_alipay_client
from services.markets.alipay_settings import AlipayEnvConfig

logger = logging.getLogger(__name__)

FACE_TO_FACE_PRODUCT_CODE = "FACE_TO_FACE_PAYMENT"
# timeout_express is whole minutes from 1m to 15d. 90 seconds is not a legal value.
# 2m still leaves time to open Alipay and confirm, then the code and the trade close together.
QR_TIMEOUT_EXPRESS: Final[str] = "2m"
QR_TIMEOUT_SECONDS: Final[int] = 120
_PRECREATE_ERRORS = (
    RequestException,
    OSError,
    TimeoutError,
    ValueError,
    TypeError,
    RuntimeError,
)


def _parse_precreate_payload(text: str) -> dict[str, Any] | None:
    """Extract the precreate response object, including certificate-mode wrappers."""
    start = text.find("{")
    if start < 0:
        return None
    try:
        parsed = json.loads(text[start:])
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, dict):
        return None
    inner = parsed.get("alipay_trade_precreate_response")
    if isinstance(inner, dict):
        return inner
    return parsed


def qr_code_from_precreate_body(body: dict[str, Any]) -> str | None:
    """Return the QR payload when Alipay accepted the precreate call."""
    code = body.get("code")
    if code not in (None, "10000"):
        return None
    qr_code = body.get("qr_code")
    if isinstance(qr_code, str) and qr_code.strip():
        return qr_code.strip()
    return None


def precreate_qr_code(
    *,
    cfg: AlipayEnvConfig,
    out_trade_no: str,
    total_amount_yuan: str,
    subject: str,
    notify_url: str,
) -> str:
    """Call ``alipay.trade.precreate`` and return the code the buyer scans."""
    client = build_alipay_client(cfg)
    model = AlipayTradePrecreateModel()
    model.out_trade_no = out_trade_no
    model.total_amount = total_amount_yuan
    model.subject = subject
    model.product_code = FACE_TO_FACE_PRODUCT_CODE
    model.timeout_express = QR_TIMEOUT_EXPRESS
    request = AlipayTradePrecreateRequest(biz_model=model)
    request.notify_url = notify_url
    apply_cert_sns(request, cfg)
    try:
        raw = client.execute(request)
    except ResponseException as exc:
        parsed = _parse_precreate_payload(str(exc))
        qr_code = qr_code_from_precreate_body(parsed) if parsed else None
        if qr_code:
            return qr_code
        logger.warning("[Markets] Alipay precreate failed: %s", exc)
        raise ValueError("alipay_precreate_failed") from exc
    except _PRECREATE_ERRORS as exc:
        logger.warning("[Markets] Alipay precreate failed: %s", exc)
        raise ValueError("alipay_precreate_failed") from exc
    if raw is None:
        raise ValueError("alipay_precreate_failed")
    parsed = raw if isinstance(raw, dict) else _parse_precreate_payload(str(raw))
    qr_code = qr_code_from_precreate_body(parsed) if parsed else None
    if not qr_code:
        logger.warning("[Markets] Alipay precreate returned no qr_code")
        raise ValueError("alipay_precreate_failed")
    return qr_code
