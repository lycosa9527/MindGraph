"""Search ModelScope MCP marketplace listings and read uploaded connector JSON."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any
from urllib.parse import quote, urlparse

import httpx2
from pydantic import BaseModel, Field

from services.features.teaching_mcp_connector import validated_connector_url

_API = "https://www.modelscope.cn/openapi/v1/mcp/servers"
_MAX_METADATA = 512 * 1024
_PAGE_SIZE = 20
_MAX_PAGE = 5
_FEATURED_SIZE = 10
_FEATURED_DETAIL_LIMIT = 12
_FEATURED_SEARCHES = ("学术", "论文", "教育", "课程")
_EDUCATION = re.compile(
    r"教育|教学|课程|论文|学术|学习|学校|课件|education|teaching|classroom|curriculum|lesson|school|paper|academic",
    re.IGNORECASE,
)
_UPLOAD_BYTES = 64 * 1024
_NAME = 80
_URL = 500
_DESCRIPTION = 1000
_PUBLISHER = 160
_VERSION = 64


class CatalogUnavailable(Exception):
    """The ModelScope MCP marketplace response did not satisfy the public listing contract."""


class ConnectorCatalogItem(BaseModel):
    """One installable remote MCP listing. Tokens are never part of the catalog."""

    name: str = Field(min_length=1, max_length=_NAME)
    description: str = Field(default="", max_length=_DESCRIPTION)
    publisher: str = Field(default="", max_length=_PUBLISHER)
    url: str = Field(min_length=8, max_length=_URL)
    version: str = Field(default="", max_length=_VERSION)


class CatalogPage(BaseModel):
    """One marketplace page. ``more`` is false after the last hosted page ModelScope will return."""

    items: list[ConnectorCatalogItem]
    more: bool


class ConnectorDraft(BaseModel):
    """A connector the teacher can install from an uploaded file."""

    name: str = Field(min_length=1, max_length=_NAME)
    url: str = Field(min_length=8, max_length=_URL)


def _text(row: dict[str, Any], key: str, limit: int) -> str:
    value = row.get(key)
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def _localized(row: dict[str, Any], chinese: bool, key: str, limit: int) -> str:
    locales = row.get("locales")
    if isinstance(locales, dict):
        block = locales.get("zh" if chinese else "en")
        if isinstance(block, dict):
            text = _text(block, key, limit)
            if text:
                return text
    if chinese and key == "name":
        return _text(row, "chinese_name", limit) or _text(row, "name", limit)
    return _text(row, key, limit)


async def _read(response: httpx2.Response) -> bytes:
    if response.status_code != 200 or response.headers.get("content-encoding", "identity").lower() != "identity":
        raise CatalogUnavailable
    data = bytearray()
    async for chunk in response.aiter_bytes():
        if len(data) + len(chunk) > _MAX_METADATA:
            raise CatalogUnavailable
        data.extend(chunk)
    return bytes(data)


async def _payload(response: httpx2.Response) -> dict[str, Any]:
    raw = await _read(response)
    payload = json.loads(raw)
    if not isinstance(payload, dict) or payload.get("success") is not True or not isinstance(payload.get("data"), dict):
        raise CatalogUnavailable
    return payload["data"]


def _remote_url(detail: dict[str, Any]) -> str:
    configs = detail.get("server_config")
    if not isinstance(configs, list):
        return ""
    for config in configs:
        if not isinstance(config, dict) or config.get("transport") not in (None, "streamable_http"):
            continue
        servers = config.get("mcpServers")
        if not isinstance(servers, dict):
            continue
        for spec in servers.values():
            if not isinstance(spec, dict):
                continue
            url = validated_connector_url(_text(spec, "url", _URL))
            if url and "?" not in url:
                return url
    return ""


async def _detail(client: httpx2.AsyncClient, server_id: str) -> dict[str, Any] | None:
    path = quote(server_id, safe="@/")
    async with client.stream("GET", f"{_API}/{path}") as response:
        if response.status_code == 429:
            raise CatalogUnavailable
        if response.status_code != 200:
            return None
        return await _payload(response)


def _more(total: int, page_number: int) -> bool:
    shown = page_number * _PAGE_SIZE
    ceiling = min(total, _MAX_PAGE * _PAGE_SIZE) if total > 0 else 0
    return shown < ceiling


async def _listings(
    client: httpx2.AsyncClient, keyword: str, chinese: bool, page_number: int, budget: list[int]
) -> CatalogPage:
    body = {
        "page_number": page_number,
        "page_size": _PAGE_SIZE,
        "search": keyword,
        "filter": {"is_hosted": True},
    }
    async with client.stream("PUT", _API, json=body) as response:
        data = await _payload(response)
    rows = data.get("mcp_server_list")
    total = data.get("total_count")
    if not isinstance(rows, list) or not isinstance(total, int):
        raise CatalogUnavailable
    items: list[ConnectorCatalogItem] = []
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if budget[0] <= 0:
            break
        if not isinstance(row, dict):
            continue
        server_id = _text(row, "id", 160)
        if not server_id:
            continue
        budget[0] -= 1
        if index:
            await asyncio.sleep(0.12)
        try:
            detail = await _detail(client, server_id)
        except CatalogUnavailable:
            break
        url = _remote_url(detail or {})
        if not url or url in seen:
            continue
        name = _localized(row, chinese, "name", _NAME)
        if not name:
            continue
        seen.add(url)
        publisher = server_id.split("/", 1)[0][:_PUBLISHER]
        items.append(
            ConnectorCatalogItem(
                name=name,
                description=_localized(row, chinese, "description", _DESCRIPTION),
                publisher=publisher,
                url=url,
                version="",
            )
        )
    return CatalogPage(items=items, more=_more(total, page_number))


async def search(client: httpx2.AsyncClient, keyword: str, chinese: bool, page_number: int) -> CatalogPage:
    """Return one page of hosted ModelScope listings with a public Streamable HTTP URL."""
    if page_number > _MAX_PAGE:
        return CatalogPage(items=[], more=False)
    return await _listings(client, keyword, chinese, page_number, [_PAGE_SIZE])


def _education_related(item: ConnectorCatalogItem) -> bool:
    return _EDUCATION.search(f"{item.name} {item.description}") is not None


async def featured(client: httpx2.AsyncClient, chinese: bool) -> CatalogPage:
    """Return the first education-related page. Later pages continue through hosted listings."""
    items: list[ConnectorCatalogItem] = []
    seen: set[str] = set()
    budget = [_FEATURED_DETAIL_LIMIT]
    for term in _FEATURED_SEARCHES:
        page = await _listings(client, term, chinese, 1, budget)
        for item in page.items:
            if item.url in seen or not _education_related(item):
                continue
            seen.add(item.url)
            items.append(item)
            if len(items) >= _FEATURED_SIZE:
                return CatalogPage(items=items, more=True)
        if budget[0] <= 0:
            break
    return CatalogPage(items=items, more=True)


def _draft(name: str, url: str) -> ConnectorDraft | None:
    cleaned = validated_connector_url(url)
    label = name.strip()[:_NAME]
    if not label:
        host = urlparse(cleaned).hostname or ""
        label = host[:_NAME]
    if not label or not cleaned:
        return None
    return ConnectorDraft(name=label, url=cleaned)


def parse_upload(raw: bytes) -> list[ConnectorDraft]:
    """Read one uploaded JSON connector or mcpServers map."""
    if not raw or len(raw) > _UPLOAD_BYTES:
        raise ValueError("Invalid connector file")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid connector file") from exc
    drafts: list[ConnectorDraft] = []
    if isinstance(payload, dict) and isinstance(payload.get("mcpServers"), dict):
        for name, spec in payload["mcpServers"].items():
            if not isinstance(name, str) or not isinstance(spec, dict):
                continue
            draft = _draft(name, _text(spec, "url", _URL))
            if draft is not None:
                drafts.append(draft)
    elif isinstance(payload, dict):
        draft = _draft(_text(payload, "name", _NAME), _text(payload, "url", _URL))
        if draft is not None:
            drafts.append(draft)
    elif isinstance(payload, list):
        for row in payload:
            if not isinstance(row, dict):
                continue
            draft = _draft(_text(row, "name", _NAME), _text(row, "url", _URL))
            if draft is not None:
                drafts.append(draft)
    if not drafts:
        raise ValueError("Invalid connector file")
    unique: list[ConnectorDraft] = []
    seen: set[str] = set()
    for draft in drafts:
        if draft.url in seen:
            continue
        seen.add(draft.url)
        unique.append(draft)
    return unique
