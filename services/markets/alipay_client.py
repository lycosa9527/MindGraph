"""
Create configured Alipay Open Platform client.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import re
from typing import Any

import httpx2
from alipay.aop.api.AlipayClientConfig import AlipayClientConfig
from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
from alipay.aop.api.exception.Exception import RequestException, ResponseException

from services.markets.alipay_notify import verify_rsa2
from services.markets.alipay_settings import AlipayEnvConfig

_GATEWAY_TIMEOUT = httpx2.Timeout(5.0, connect=3.0)


def _signed_response(text: str, method: str, public_key: str) -> str:
    """Verify the original JSON object bytes, independent of certificate metadata order.

    The SDK 3.7 parser expects ``sign`` immediately after the response object.
    Certificate responses can put ``alipay_cert_sn`` between them instead.
    """
    name = method.replace(".", "_") + "_response"
    envelope = json.loads(text)
    if not isinstance(envelope, dict) or not isinstance(envelope.get(name), dict):
        raise ResponseException("Unexpected Alipay response envelope")
    signature = envelope.get("sign")
    match = re.search(rf'"{re.escape(name)}"\s*:\s*', text)
    if not match or not isinstance(signature, str):
        raise ResponseException("Missing Alipay response signature")
    start = match.end()
    _, end = json.JSONDecoder().raw_decode(text, start)
    body = text[start:end]
    if not verify_rsa2(body.encode("utf-8"), signature, public_key):
        raise ResponseException("Alipay response verification failed")
    return body


class AlipayGatewayClient(DefaultAlipayClient):
    """SDK page signing plus synchronous, certificate-aware JSON API calls."""

    def __init__(self, config: AlipayClientConfig) -> None:
        # Supplying a logger makes the SDK log complete signed forms and responses.
        super().__init__(config)
        self.config = config

    def execute(self, request: Any) -> str:
        """POST SDK-signed form data with bounded connect, read and write waits."""
        method = request.get_params()["method"]
        signed_form = self.sdk_execute(request)
        try:
            response = httpx2.post(
                self.config.server_url,
                content=signed_form,
                headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"},
                timeout=_GATEWAY_TIMEOUT,
            )
            response.raise_for_status()
        except httpx2.HTTPError as exc:
            raise RequestException("Alipay gateway request failed") from exc
        try:
            return _signed_response(response.content.decode("utf-8"), method, self.config.alipay_public_key)
        except ValueError as exc:
            raise ResponseException("Invalid Alipay JSON response") from exc


def build_alipay_client(cfg: AlipayEnvConfig) -> AlipayGatewayClient:
    """Build the official Python 通用版 client (RSA2, gateway.do)."""
    client_config = AlipayClientConfig(sandbox_debug=False)
    client_config.server_url = cfg.server_url
    client_config.app_id = cfg.app_id
    client_config.app_private_key = cfg.app_private_key
    client_config.alipay_public_key = cfg.alipay_public_key
    client_config.sign_type = "RSA2"
    return AlipayGatewayClient(client_config)


def apply_cert_sns(request: Any, cfg: AlipayEnvConfig) -> None:
    """Attach certificate-mode serials when the open-platform app requires them."""
    if cfg.uses_certificate_mode:
        request.add_other_text_param("app_cert_sn", cfg.app_cert_sn)
        request.add_other_text_param("alipay_root_cert_sn", cfg.alipay_root_cert_sn)
