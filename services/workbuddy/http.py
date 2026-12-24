"""Loopback REST helper for WorkBuddy MCP library tools.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional
from urllib.parse import urlparse

import httpx2

from config.settings import config
from services.utils.error_types import BACKGROUND_INFRA_ERRORS

logger = logging.getLogger(__name__)

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def internal_base_url() -> str:
    """Loopback origin for MCP tool REST calls."""
    default = f"http://127.0.0.1:{config.port}"
    override = (os.environ.get("MCP_HTTP_INTERNAL_BASE_URL") or "").strip().rstrip("/")
    if not override:
        return default
    parsed = urlparse(override)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in _LOOPBACK_HOSTS:
        logger.warning("[WorkBuddy] Ignoring non-loopback MCP_HTTP_INTERNAL_BASE_URL=%r", override)
        return default
    return override


async def rest_json(
    method: str,
    path: str,
    headers: dict[str, str],
    *,
    json_body: Optional[dict[str, Any]] = None,
    params: Optional[dict[str, Any]] = None,
    timeout_sec: float = 60.0,
) -> tuple[int, Any]:
    """Call a MindGraph REST path and return status plus parsed JSON or text."""
    url = f"{internal_base_url()}{path}"
    timeout = httpx2.Timeout(timeout_sec, connect=15.0)
    try:
        async with httpx2.AsyncClient(timeout=timeout) as client:
            response = await client.request(
                method,
                url,
                headers=headers,
                json=json_body,
                params=params,
            )
    except (httpx2.HTTPError, *BACKGROUND_INFRA_ERRORS) as exc:
        logger.warning("[WorkBuddy] REST %s %s failed: %s", method, path, exc)
        return 503, {"ok": False, "error": "rest_unavailable"}
    return _parsed_rest_result(method, path, response.status_code, response.text)


async def rest_multipart(
    path: str,
    headers: dict[str, str],
    *,
    data: dict[str, str],
    files: dict[str, tuple[str, bytes, str]],
    timeout_sec: float = 60.0,
) -> tuple[int, Any]:
    """POST multipart form data. Drops JSON Content-Type so the boundary can be set."""
    url = f"{internal_base_url()}{path}"
    timeout = httpx2.Timeout(timeout_sec, connect=15.0)
    cleaned = {key: value for key, value in headers.items() if key.lower() != "content-type"}
    try:
        async with httpx2.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                url,
                headers=cleaned,
                data=data,
                files=files,
            )
    except (httpx2.HTTPError, *BACKGROUND_INFRA_ERRORS) as exc:
        logger.warning("[WorkBuddy] REST POST %s failed: %s", path, exc)
        return 503, {"ok": False, "error": "rest_unavailable"}
    return _parsed_rest_result("POST", path, response.status_code, response.text)


def _parsed_rest_result(method: str, path: str, status: int, text: str) -> tuple[int, Any]:
    try:
        payload: Any = json.loads(text) if text else None
    except json.JSONDecodeError:
        payload = text
    if status >= 400:
        logger.warning("[WorkBuddy] REST %s %s status=%s", method, path, status)
    return status, payload


def rest_error(status: int, payload: Any) -> str:
    """Format a REST failure for an MCP tool result."""
    if isinstance(payload, (dict, list)):
        body = json.dumps(payload, ensure_ascii=False)
    else:
        body = str(payload or "")
    return f"HTTP {status}: {body[:2000]}"
