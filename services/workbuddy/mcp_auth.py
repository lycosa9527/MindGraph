"""Resolve the MindGraph user for an MCP tool call.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from typing import Any, Optional

from fastapi import HTTPException

from models.domain.auth import User
from utils.auth.mg_client import MG_CLIENT_HEADER
from utils.auth.user_tokens import validate_user_token

logger = logging.getLogger(__name__)

_DEFAULT_MG_CLIENT = "workbuddy"


def header_value(headers: Mapping[str, str], name: str) -> str:
    """Read a header by name (case-insensitive)."""
    direct = headers.get(name)
    if direct is not None:
        return direct.strip()
    lowered = name.lower()
    for key, value in headers.items():
        if key.lower() == lowered:
            return value.strip()
    return ""


def auth_headers_from_mapping(incoming: Mapping[str, str]) -> dict[str, str]:
    """Build REST headers from MCP request headers."""
    auth = header_value(incoming, "authorization")
    account = header_value(incoming, "x-mg-account")
    if not auth.lower().startswith("bearer "):
        raise ValueError("Authorization header must be Bearer token (mgat_...).")
    token = auth[7:].strip()
    if not token.startswith("mgat_"):
        raise ValueError("Authorization header must be Bearer token (mgat_...).")
    if not account:
        raise ValueError("X-MG-Account header is required (account phone number).")
    mg_client = header_value(incoming, MG_CLIENT_HEADER) or _DEFAULT_MG_CLIENT
    request_id = header_value(incoming, "x-request-id") or str(uuid.uuid4())
    return {
        "Authorization": f"Bearer {token}",
        "X-MG-Account": account,
        MG_CLIENT_HEADER: mg_client,
        "X-Request-Id": request_id,
        "Content-Type": "application/json",
        "Accept": "application/json, text/plain, */*",
    }


async def user_from_headers(headers: dict[str, str]) -> User:
    """Validate mgat_ + account and return the user."""
    auth = headers.get("Authorization") or ""
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    account = headers.get("X-MG-Account") or ""
    try:
        return await validate_user_token(token, account, None)
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc


def mcp_headers_or_error(ctx: Any) -> dict[str, str]:
    """Extract MCP auth headers or raise ValueError."""
    try:
        incoming = ctx.headers
    except ValueError as exc:
        raise ValueError(
            "MCP tool requires Streamable HTTP with a Starlette request context; "
            "Authorization and X-MG-Account headers are missing."
        ) from exc
    if incoming is None:
        raise ValueError(
            "MCP tool requires Streamable HTTP with a Starlette request context; "
            "Authorization and X-MG-Account headers are missing."
        )
    return auth_headers_from_mapping(incoming)


async def mcp_tool_session(
    ctx: Optional[Any],
) -> tuple[Optional[dict[str, str]], Optional[int], str]:
    """Resolve MCP REST headers and user id, or an error string."""
    if ctx is None:
        logger.warning("[WorkBuddy] MCP tool missing context")
        return None, None, "Error: MCP context is required."
    try:
        headers = mcp_headers_or_error(ctx)
        user = await user_from_headers(headers)
    except ValueError as exc:
        logger.warning("[WorkBuddy] MCP auth failed: %s", exc)
        return None, None, f"Error: {exc}"
    return headers, int(user.id), ""
