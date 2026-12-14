"""
Cancel Alipay periodic agreement (subscription unsign).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
from http.client import HTTPException

from alipay.aop.api.domain.AlipayUserAgreementUnsignModel import AlipayUserAgreementUnsignModel
from alipay.aop.api.exception.Exception import RequestException, ResponseException
from alipay.aop.api.request.AlipayUserAgreementUnsignRequest import AlipayUserAgreementUnsignRequest

from services.markets.alipay_client import apply_cert_sns, build_alipay_client
from services.markets.alipay_settings import AlipayEnvConfig


def unsign_agreement(*, cfg: AlipayEnvConfig, agreement_no: str) -> None:
    """Require an explicit gateway success before recording local cancellation."""
    if not agreement_no.strip():
        raise ValueError("An agreement number is required")
    try:
        client = build_alipay_client(cfg)
        model = AlipayUserAgreementUnsignModel()
        model.agreement_no = agreement_no
        request = AlipayUserAgreementUnsignRequest(biz_model=model)
        apply_cert_sns(request, cfg)
        response = client.execute(request)
        body = json.loads(response) if isinstance(response, (bytes, str)) else response
    except (RequestException, ResponseException, HTTPException, OSError, TypeError, ValueError, RuntimeError) as exc:
        raise RuntimeError("Alipay agreement cancellation failed") from exc

    if not isinstance(body, dict) or "error_response" in body:
        raise RuntimeError("Invalid Alipay cancellation response")
    result = body.get("alipay_user_agreement_unsign_response", body)
    if not isinstance(result, dict) or str(result.get("code")) != "10000":
        raise RuntimeError("Alipay did not confirm agreement cancellation")
