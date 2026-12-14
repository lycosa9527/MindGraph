"""
Alipay gateway configuration from environment.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import os
import re
from dataclasses import dataclass, field
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.exceptions import UnsupportedAlgorithm

from services.markets.alipay_certs import (
    AlipayCertMaterial,
    cert_bundle_present,
    is_merchant_pid,
    load_cert_material_from_dir,
    load_rsa_private_key,
    load_rsa_public_key,
    pkcs1_one_line,
    public_key_one_line,
)

DEFAULT_ALIPAY_CERT_DIR = "data/alipay-certs"

ALIPAY_GATEWAY_PRODUCTION = "https://openapi.alipay.com/gateway.do"
ALIPAY_GATEWAY_SANDBOX = "https://openapi-sandbox.dl.alipaydev.com/gateway.do"
_SANDBOX_APP_ID_PREFIX = "9021"
_LIVE_APP_ID_PREFIX = "2021"


@dataclass(frozen=True)
class AlipayEnvConfig:
    """Alipay Open Platform settings for 电脑网站支付.

    Product docs live under OpenAPI v3 (``alipay.trade.page.pay``). Official
    Python support is the 通用版 SDK: ``page_execute`` posts a signed HTML
    form to ``gateway.do`` (method version ``1.0``). Certificate-mode apps
    also send ``app_cert_sn`` and ``alipay_root_cert_sn``.
    """

    app_id: str
    app_private_key: str = field(repr=False)
    alipay_public_key: str
    sandbox: bool
    notify_base_url: str
    sign_scene: str
    personal_product_code: str
    app_cert_sn: str = ""
    alipay_root_cert_sn: str = ""
    seller_id: str = ""

    @property
    def server_url(self) -> str:
        """Alipay gateway URL (production or current sandbox host)."""
        if self.sandbox:
            return ALIPAY_GATEWAY_SANDBOX
        return ALIPAY_GATEWAY_PRODUCTION

    @property
    def uses_certificate_mode(self) -> bool:
        """True when the open-platform app is 证书模式."""
        return bool(self.app_cert_sn and self.alipay_root_cert_sn)


def _valid_notify_base(value: str, *, sandbox: bool) -> bool:
    """Require an origin suitable for appending the callback path."""
    if re.search(r'[\s\\<>"?#]', value):
        return False
    try:
        url = urlsplit(value)
        host = url.hostname
        if not host or url.username is not None or url.port == 0 or url.path.rstrip("/"):
            return False
    except ValueError:
        return False
    if host == "your-domain.com" or url.netloc.endswith(":"):
        return False
    if sandbox:
        return url.scheme in ("http", "https")
    if url.scheme != "https":
        return False
    try:
        return ip_address(host).is_global
    except ValueError:
        labels = host.split(".")
        return (
            len(labels) > 1
            and labels[-1] != "localhost"
            and not labels[-1].isdigit()
            and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
        )


def alipay_gateway_problems(app_id: str, *, sandbox: bool, notify_base: str) -> list[str]:
    """Return app ID, environment and callback errors before loading credentials."""
    problems: list[str] = []
    if not re.fullmatch(r"[0-9]{16}", app_id):
        problems.append("ALIPAY_APP_ID (16 digits)")
    if app_id.startswith(_SANDBOX_APP_ID_PREFIX) and not sandbox:
        problems.append("ALIPAY_SANDBOX=true (app id 9021… is a sandbox app)")
    if app_id.startswith(_LIVE_APP_ID_PREFIX) and sandbox:
        problems.append("ALIPAY_SANDBOX=false (app id 2021… is a live app)")
    if not _valid_notify_base(notify_base, sandbox=sandbox):
        problems.append("ALIPAY_NOTIFY_BASE_URL=https://your-public-host")
    return problems


def resolve_alipay_cert_dir() -> Path:
    """Cert upload folder; defaults to ``data/alipay-certs`` on the server."""
    raw = os.getenv("ALIPAY_CERT_DIR", DEFAULT_ALIPAY_CERT_DIR).strip()
    if not raw:
        return Path(DEFAULT_ALIPAY_CERT_DIR)
    return Path(raw)


def _load_material(app_id: str) -> AlipayCertMaterial:
    """An explicitly selected or installed certificate bundle must load as a unit."""
    cert_dir = resolve_alipay_cert_dir()
    if os.getenv("ALIPAY_CERT_DIR", "").strip() or cert_bundle_present(cert_dir, app_id):
        return load_cert_material_from_dir(cert_dir, app_id)
    if any(cert_dir.glob("*.crt")):
        raise ValueError("Incomplete Alipay certificate directory")
    private_key = load_rsa_private_key(os.getenv("ALIPAY_APP_PRIVATE_KEY", ""))
    public_key = load_rsa_public_key(os.getenv("ALIPAY_ALIPAY_PUBLIC_KEY", ""))
    return AlipayCertMaterial(
        app_private_key_pkcs1=pkcs1_one_line(private_key),
        alipay_public_key=public_key_one_line(public_key),
        app_cert_sn="",
        alipay_root_cert_sn="",
        seller_id="",
    )


def _read_alipay_config() -> tuple[AlipayEnvConfig | None, list[str]]:
    """Use the same validation for feature startup and runtime configuration reloads."""
    app_id = os.getenv("ALIPAY_APP_ID", "").strip()
    flag = os.getenv("ALIPAY_SANDBOX", "false").strip().lower()
    sandbox = flag in ("true", "yes", "1")
    notify_base = os.getenv("ALIPAY_NOTIFY_BASE_URL", "").strip().rstrip("/")
    problems = alipay_gateway_problems(app_id, sandbox=sandbox, notify_base=notify_base)
    if not sandbox and flag not in ("false", "no", "0"):
        problems.append("ALIPAY_SANDBOX=true or false")
    if problems:
        return None, problems

    try:
        material = _load_material(app_id)
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm):
        return None, [
            "Check ALIPAY_CERT_DIR (one matching private key and three valid certificates) "
            "or ALIPAY_APP_PRIVATE_KEY + ALIPAY_ALIPAY_PUBLIC_KEY (RSA)."
        ]
    seller_id = os.getenv("ALIPAY_SELLER_ID", "").strip() or material.seller_id
    if (seller_id or not sandbox) and not is_merchant_pid(seller_id):
        return None, ["ALIPAY_SELLER_ID (16-digit merchant PID starting with 2088)"]
    if material.seller_id and seller_id != material.seller_id:
        return None, ["ALIPAY_SELLER_ID must match the app certificate merchant PID"]

    config = AlipayEnvConfig(
        app_id=app_id,
        app_private_key=material.app_private_key_pkcs1,
        alipay_public_key=material.alipay_public_key,
        sandbox=sandbox,
        notify_base_url=notify_base,
        sign_scene=os.getenv("ALIPAY_SIGN_SCENE", "INDUSTRY|DIGITAL_MEDIA").strip(),
        personal_product_code=os.getenv("ALIPAY_PERSONAL_PRODUCT_CODE", "CYCLE_PAY_AUTH_P").strip(),
        app_cert_sn=material.app_cert_sn,
        alipay_root_cert_sn=material.alipay_root_cert_sn,
        seller_id=seller_id,
    )
    return config, []


def alipay_config_problems() -> list[str]:
    """Return operator-facing setup errors without including key material."""
    return _read_alipay_config()[1]


def load_alipay_config() -> AlipayEnvConfig | None:
    """Return a valid config, or None when payments cannot be initialized."""
    return _read_alipay_config()[0]
