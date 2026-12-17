"""
Build Alipay PC page-pay HTML form via official SDK page_execute.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from alipay.aop.api.domain.AlipayTradePagePayModel import AlipayTradePagePayModel
from alipay.aop.api.exception.Exception import RequestException
from alipay.aop.api.request.AlipayTradePagePayRequest import AlipayTradePagePayRequest

from services.markets.alipay_client import apply_cert_sns, build_alipay_client
from services.markets.alipay_common import (
    PAGE_PAY_PRODUCT_CODE,
    page_pay_subject,
    yuan_str_to_minor,
)
from services.markets.alipay_settings import AlipayEnvConfig

_ALIPAY_TIMEZONE = ZoneInfo("Asia/Shanghai")


def build_page_pay_form_html(
    *,
    cfg: AlipayEnvConfig,
    out_trade_no: str,
    total_amount_yuan: str,
    subject: str,
    notify_url: str,
    return_url: str | None,
    expires_at: datetime,
) -> str:
    """Build a signed POST form using the original checkout deadline, never a fresh timeout."""
    if not yuan_str_to_minor(total_amount_yuan):
        raise ValueError("Alipay requires a positive amount in whole fen")
    model = AlipayTradePagePayModel()
    model.out_trade_no = out_trade_no
    model.total_amount = total_amount_yuan
    model.subject = page_pay_subject(subject) or out_trade_no
    model.product_code = PAGE_PAY_PRODUCT_CODE
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    model.time_expire = expires_at.astimezone(_ALIPAY_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")
    model.integration_type = "PCWEB"

    request = AlipayTradePagePayRequest(biz_model=model)
    request.notify_url = notify_url
    if return_url:
        request.return_url = return_url
    apply_cert_sns(request, cfg)

    try:
        return build_alipay_client(cfg).page_execute(request, http_method="POST")
    except RequestException as exc:
        raise RuntimeError("Alipay page-pay form generation failed") from exc
