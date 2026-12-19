"""
Send transactional mail through the Resend HTTP API.

Share invites use this path. Login and register codes stay on Tencent SES.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import os
from typing import Optional, Protocol

import httpx2

logger = logging.getLogger(__name__)

_REQUEST_TIMEOUT_SECONDS = 15.0
_HTTP_ERRORS: tuple[type[Exception], ...] = (httpx2.HTTPError,)


class _ResendResponse(Protocol):
    """HTTP response fields used after a Resend POST."""

    status_code: int
    text: str


class _ResendClient(Protocol):
    """Async client that can POST to Resend."""

    async def post(self, url: str, json: dict[str, object], headers: dict[str, str]) -> _ResendResponse:
        """Send one JSON request."""
        raise NotImplementedError

    async def aclose(self) -> None:
        """Close the client when this module created it."""
        raise NotImplementedError


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def resend_mail_ready() -> bool:
    """True when Resend is selected and the from-address and API key are set."""
    has_key = bool(_env("RESEND_API_KEY"))
    has_from = bool(_env("MAIL_DEFAULT_SEND_FROM"))
    return _env("MAIL_TYPE").lower() == "resend" and has_key and has_from


def _resend_emails_url() -> str:
    base = _env("RESEND_API_URL", "https://api.resend.com").rstrip("/")
    return f"{base}/emails"


async def send_resend_email(
    *,
    to_email: str,
    subject: str,
    html: str,
    text: str,
    client: Optional[_ResendClient] = None,
) -> bool:
    """POST one message to Resend. Returns False when the provider rejects it."""
    if not resend_mail_ready():
        logger.warning("[ResendMail] skipped send: Resend env is incomplete")
        return False
    payload = {
        "from": _env("MAIL_DEFAULT_SEND_FROM"),
        "to": [to_email],
        "subject": subject,
        "html": html,
        "text": text,
    }
    headers = {
        "Authorization": f"Bearer {_env('RESEND_API_KEY')}",
        "Content-Type": "application/json",
    }
    owns_client = client is None
    http_client = client or httpx2.AsyncClient(timeout=httpx2.Timeout(_REQUEST_TIMEOUT_SECONDS))
    try:
        response = await http_client.post(_resend_emails_url(), json=payload, headers=headers)
    except _HTTP_ERRORS as exc:
        logger.error("[ResendMail] HTTP error: %s", exc)
        return False
    finally:
        if owns_client:
            await http_client.aclose()
    if response.status_code not in {200, 201}:
        logger.error(
            "[ResendMail] non-success status=%s body=%s",
            response.status_code,
            response.text[:200],
        )
        return False
    return True
