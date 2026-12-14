"""
Verify Alipay async notification signatures (RSA2 / SHA256).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import base64
import logging
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

from services.markets.alipay_certs import load_rsa_public_key
from services.markets.alipay_common import get_notify_str

logger = logging.getLogger(__name__)


def _build_sign_message(params: Mapping[str, Any]) -> bytes:
    """Build the string Alipay signs for async notify (sorted key=value)."""
    text = "&".join(
        f"{key}={value}"
        for key in sorted(params)
        if key not in ("sign", "sign_type") and (value := get_notify_str(params, key))
    )
    return text.encode("utf-8")


def verify_rsa2(message: bytes, sign: str, alipay_public_key_material: str) -> bool:
    """Verify an RSA2 signature over the exact Alipay message bytes."""
    try:
        signature = base64.b64decode(sign, validate=True)
        public_key = load_rsa_public_key(alipay_public_key_material)
        public_key.verify(signature, message, padding.PKCS1v15(), hashes.SHA256())
    except (InvalidSignature, ValueError, TypeError, UnsupportedAlgorithm):
        return False
    return True


def verify_async_notify(params: Mapping[str, Any], alipay_public_key_material: str) -> bool:
    """Return True if ``sign`` matches RSA2 (SHA256) over sorted parameters."""
    sign = get_notify_str(params, "sign")
    if not sign or get_notify_str(params, "sign_type") != "RSA2":
        logger.warning("[Markets] Missing Alipay signature or unsupported sign_type")
        return False
    return verify_rsa2(_build_sign_message(params), sign, alipay_public_key_material)
