"""ModelScope MCP marketplace search and uploaded connector JSON."""

import json
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx2
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from config.database import get_async_db
from routers.api import router
from services.features import teaching_connector_catalog as catalog
from services.features import teaching_workspace as storage
from utils.auth import get_current_user

_ROOT = "/api/teaching-workspace/connectors/catalog"
_LIST = {
    "success": True,
    "data": {
        "total_count": 40,
        "mcp_server_list": [
            {
                "id": "campus/docs",
                "name": "Classroom docs",
                "chinese_name": "课堂资料",
                "description": "Search classroom teaching docs.",
                "locales": {
                    "zh": {"name": "课堂资料", "description": "检索课堂教学资料。"},
                    "en": {"name": "Classroom docs", "description": "Search classroom teaching docs."},
                },
            },
            {
                "id": "campus/stdio",
                "name": "Local notes",
                "chinese_name": "本地笔记",
                "description": "Runs on the teacher computer.",
            },
            {
                "id": "campus/private",
                "name": "Private docs",
                "chinese_name": "内网资料",
                "description": "Should be dropped.",
            },
        ],
    },
}
_DETAILS = {
    "campus/docs": {
        "success": True,
        "data": {
            "server_config": [
                {
                    "transport": "streamable_http",
                    "mcpServers": {"docs": {"url": "https://mcp.example.com/docs"}},
                }
            ]
        },
    },
    "campus/stdio": {
        "success": True,
        "data": {"server_config": [{"transport": "stdio", "mcpServers": {"notes": {"command": "uvx"}}}]},
    },
    "campus/private": {
        "success": True,
        "data": {
            "server_config": [
                {
                    "transport": "streamable_http",
                    "mcpServers": {"private": {"url": "https://127.0.0.1/mcp"}},
                }
            ]
        },
    },
}


def test_parse_upload_reads_mcp_servers_and_skips_private_urls() -> None:
    """Uploaded JSON keeps public HTTPS remotes and ignores tokens."""
    raw = b"""{
      "mcpServers": {
        "Campus": {"url": "https://mcp.example.com/campus", "headers": {"Authorization": "secret"}},
        "Loopback": {"url": "https://127.0.0.1/mcp"}
      }
    }"""
    drafts = catalog.parse_upload(raw)
    assert [(item.name, item.url) for item in drafts] == [("Campus", "https://mcp.example.com/campus")]
    with pytest.raises(ValueError):
        catalog.parse_upload(b'{"name": "Bad", "url": "http://mcp.example.com"}')


@pytest.fixture(name="upstream")
def fixture_upstream(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Serve ModelScope list and detail pages and refuse any other outbound call."""

    async def send(request: httpx2.Request) -> httpx2.Response:
        if request.url.host != "www.modelscope.cn":
            raise AssertionError(f"Unexpected host {request.url.host}")
        if request.method == "PUT" and request.url.path == "/openapi/v1/mcp/servers":
            return httpx2.Response(200, json=_LIST, headers={"content-encoding": "identity"})
        prefix = "/openapi/v1/mcp/servers/"
        if request.method == "GET" and request.url.path.startswith(prefix):
            detail = _DETAILS.get(request.url.path.removeprefix(prefix))
            if detail is None:
                return httpx2.Response(404, json={"success": False})
            return httpx2.Response(200, json=detail, headers={"content-encoding": "identity"})
        raise AssertionError(f"Unexpected catalog call {request.method} {request.url.path}")

    mocked = AsyncMock(side_effect=send)
    monkeypatch.setattr(httpx2, "AsyncClient", partial(httpx2.AsyncClient, transport=httpx2.MockTransport(mocked)))
    return mocked


@pytest.fixture(name="limiter", autouse=True)
def fixture_limiter(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Avoid Redis while keeping the catalog route reachable."""
    check = AsyncMock()
    monkeypatch.setattr("routers.api.teaching_skill_runtime.check_endpoint_rate_limit", check)
    return check


@pytest.fixture(name="client")
def fixture_client(tmp_path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Keep uploaded connectors inside the test workspace."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(storage, "LOCAL_ROOT", tmp_path / "workspace")
    monkeypatch.setattr(
        "services.features.teaching_workspace_secret.get_jwt_secret",
        lambda: "teaching-workspace-test-secret",
    )
    monkeypatch.setattr("services.features.teaching_workspace_secret.get_jwt_secret_previous", lambda: None)
    app = FastAPI()
    app.include_router(router)
    db = AsyncMock()

    def override_db() -> AsyncMock:
        return db

    def override_user() -> SimpleNamespace:
        return SimpleNamespace(id=42, role="teacher", organization_id=7)

    app.dependency_overrides[get_async_db] = override_db
    app.dependency_overrides[get_current_user] = override_user
    return TestClient(app)


def test_catalog_search_keeps_public_remote_listings(client: TestClient, upstream: AsyncMock) -> None:
    """The marketplace lists only hosted public Streamable HTTP remotes."""
    response = client.get(f"{_ROOT}?q=课堂", headers={"Accept-Language": "zh-CN"})
    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "name": "课堂资料",
                "description": "检索课堂教学资料。",
                "publisher": "campus",
                "url": "https://mcp.example.com/docs",
                "version": "",
            }
        ],
        "more": True,
    }
    put = next(call.args[0] for call in upstream.await_args_list if call.args[0].method == "PUT")
    assert put.content
    assert b'"search":"\xe8\xaf\xbe\xe5\xa0\x82"' in put.content or "课堂".encode() in put.content


def test_catalog_featured_loads_education_listings(client: TestClient, upstream: AsyncMock) -> None:
    """Opening the marketplace asks ModelScope for education-related remotes only."""
    response = client.get(_ROOT, headers={"Accept-Language": "zh-CN"})
    assert response.status_code == 200
    assert response.json()["more"] is True
    assert response.json()["items"] == [
        {
            "name": "课堂资料",
            "description": "检索课堂教学资料。",
            "publisher": "campus",
            "url": "https://mcp.example.com/docs",
            "version": "",
        }
    ]
    searches = []
    for call in upstream.await_args_list:
        request = call.args[0]
        if request.method == "PUT":
            searches.append(request.content.decode())
    assert any("教育" in body for body in searches)
    assert any("学术" in body for body in searches)


def test_catalog_next_page_continues_hosted_listings(client: TestClient, upstream: AsyncMock) -> None:
    """Scrolling past the featured page asks ModelScope for the next hosted page."""
    featured = client.get(f"{_ROOT}?page=2", headers={"Accept-Language": "zh-CN"})
    searched = client.get(f"{_ROOT}?q=课堂&page=2", headers={"Accept-Language": "zh-CN"})
    assert featured.status_code == 200
    assert featured.json()["more"] is True
    assert searched.status_code == 200
    assert searched.json()["more"] is False
    pages = [json.loads(call.args[0].content) for call in upstream.await_args_list if call.args[0].method == "PUT"]
    assert any(item["page_number"] == 1 and item["search"] == "" for item in pages)
    assert any(item["page_number"] == 2 and item["search"] == "课堂" for item in pages)


def test_upload_installs_public_connector(client: TestClient) -> None:
    """A teacher can upload a connector JSON file and see it in the account list."""
    uploaded = client.post(
        "/api/teaching-workspace/connectors/upload",
        files={
            "upload": (
                "campus.json",
                b'{"name":"Campus MCP","url":"https://mcp.example.com/api"}',
                "application/json",
            )
        },
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["items"][0]["name"] == "Campus MCP"
    listed = client.get("/api/teaching-workspace/connectors")
    assert listed.json()["items"][0]["url"] == "https://mcp.example.com/api"


def test_upload_over_capacity_does_not_partially_install(client: TestClient) -> None:
    """The connector quota is checked on the whole deduplicated batch."""
    url = "/api/teaching-workspace/connectors"
    drafts = [{"name": f"Docs {i}", "url": f"https://mcp.example.com/{i}"} for i in range(9)]
    result = client.post(f"{url}/upload", files={"upload": ("docs.json", json.dumps(drafts))})
    assert result.status_code == 409
    assert client.get(url).json() == {"items": [], "total": 0}


def test_full_page_keeps_catalog_pagination(
    client: TestClient, upstream: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The detail budget must not skip the last listings or suppress the next page."""
    rows = [{"id": f"campus/{i}", "name": f"Docs {i}"} for i in range(20)]
    monkeypatch.setitem(_LIST["data"], "mcp_server_list", rows)
    monkeypatch.setattr(catalog.asyncio, "sleep", AsyncMock())
    response = client.get(f"{_ROOT}?q=docs")
    assert response.json()["more"] is True
    assert upstream.await_count == 1 + len(rows)


def test_catalog_requires_login(limiter: AsyncMock, upstream: AsyncMock) -> None:
    """Guests cannot search the connector marketplace."""
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.get(_ROOT).status_code == 401
    limiter.assert_not_awaited()
    upstream.assert_not_awaited()


def test_catalog_rate_limit(client: TestClient, limiter: AsyncMock, upstream: AsyncMock) -> None:
    """A throttled account cannot trigger a marketplace read."""
    limiter.side_effect = HTTPException(429)
    assert client.get(_ROOT).status_code == 429
    upstream.assert_not_awaited()
