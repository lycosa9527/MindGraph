"""Per-account MCP connectors. WorkBuddy custom connectors are MCP servers."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlparse

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError

from services.features.teaching_workspace_secret import open_workspace_secret, seal_workspace_secret

MAX_CONNECTORS = 8
MAX_CONNECTOR_TOOLS = 32
_TIMEOUT = 20.0
_RESULT_LIMIT = 16_000
_BLOCKED_HOSTS = frozenset({"metadata.google.internal", "metadata.goog", "localhost"})
_MCP_CALL_ERRORS = (MCPError, ExceptionGroup, OSError, ValueError, httpx2.HTTPError, httpx2.InvalidURL)


class ConnectorError(RuntimeError):
    """The connector URL or MCP call could not be used."""


def validated_connector_url(raw: str) -> str:
    """Return a public HTTPS MCP URL, or empty when the target is unsafe."""
    text = (raw or "").strip()
    try:
        parsed = urlparse(text)
        if parsed.port == 0:
            return ""
    except ValueError:
        return ""
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.fragment:
        return ""
    host = (parsed.hostname or "").strip().lower()
    if not host or host in _BLOCKED_HOSTS or host.endswith(".local"):
        return ""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and (
        address.is_private or address.is_loopback or address.is_link_local or address.is_reserved
    ):
        return ""
    return text


def resolve_public_host(host: str) -> None:
    """Refuse a hostname that resolves to a private or reserved address."""
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ConnectorError("Connector host unavailable") from exc
    for record in records:
        address = ipaddress.ip_address(record[4][0])
        if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved:
            raise ConnectorError("Connector host unavailable")


def seal_connector_token(token: str) -> str:
    """Seal one bearer token. An empty token stays empty."""
    text = token.strip()
    return seal_workspace_secret(text) if text else ""


def connector_headers(token_sealed: str) -> dict[str, str]:
    """Build request headers. The plaintext token never leaves this process."""
    token = open_workspace_secret(token_sealed) if token_sealed else ""
    headers = {"Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _tool_text(result: Any) -> str:
    """Keep a bounded text rendering of one MCP tool result."""
    content = getattr(result, "content", None)
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            text = getattr(item, "text", None)
            if isinstance(text, str) and text:
                parts.append(text)
        if parts:
            return "\n".join(parts)[:_RESULT_LIMIT]
    try:
        return json.dumps(result.model_dump(), ensure_ascii=False)[:_RESULT_LIMIT]
    except (AttributeError, TypeError, ValueError):
        return str(result)[:_RESULT_LIMIT]


@asynccontextmanager
async def _with_session(url: str, headers: dict[str, str]) -> AsyncIterator[ClientSession]:
    """Open one Streamable HTTP MCP session to a public connector."""
    parsed = urlparse(url)
    await asyncio.to_thread(resolve_public_host, parsed.hostname or "")
    timeout = httpx2.Timeout(_TIMEOUT, connect=5.0)
    async with httpx2.AsyncClient(
        headers=headers,
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            read_stream, write_stream = streams[0], streams[1]
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session


async def list_connector_tools(url: str, token_sealed: str) -> list[dict[str, object]]:
    """Return tool names, descriptions, and input schemas from one connector."""
    tools: list[dict[str, object]] = []
    try:
        async with asyncio.timeout(_TIMEOUT), _with_session(url, connector_headers(token_sealed)) as session:
            listed = await session.list_tools()
            for tool in listed.tools[:MAX_CONNECTOR_TOOLS]:
                name = str(getattr(tool, "name", "")).strip()
                if not name:
                    continue
                description = str(getattr(tool, "description", "") or name)[:400]
                schema = getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", None)
                tools.append(
                    {
                        "name": name,
                        "description": description,
                        "schema": schema if isinstance(schema, dict) else {},
                    }
                )
    except _MCP_CALL_ERRORS as exc:
        raise ConnectorError("Connector unavailable") from exc
    return tools


async def call_connector_tool(url: str, token_sealed: str, name: str, arguments: dict[str, Any]) -> str:
    """Call one connector tool and return bounded text."""
    try:
        async with asyncio.timeout(_TIMEOUT), _with_session(url, connector_headers(token_sealed)) as session:
            result = await session.call_tool(name, arguments)
            if result.is_error:
                raise ConnectorError("Connector tool reported an error")
            return _tool_text(result)
    except _MCP_CALL_ERRORS as exc:
        raise ConnectorError("Connector call failed") from exc
