"""Isolated HTTP contract and upstream boundary tests for the teaching SkillHub proxy."""

import asyncio
import hashlib
import io
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import quote
from zipfile import ZipFile

import httpx2
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from routers.api import teaching_skill_catalog as catalog
from services.features import teaching_skill_catalog as runtime
from utils.auth import get_current_user

_ROOT = "/api/teaching-workspace/catalog"
_ZIP = f"{_ROOT}/deck/download?version=1.0.2"
_HOST = "skillhub-1388575217.cos.accelerate.myqcloud.com"
_OBJECT = f"https://{_HOST}/skills/deck/1.0.2/files/"
_MAIN = {"path": "SKILL.md", "size": 4}
_MANIFEST = {"version": "1.0.2", "files": [_MAIN]}


@pytest.fixture(name="upstream", autouse=True)
def fixture_upstream(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Intercept every outbound request, including attempts to follow redirects."""
    send = AsyncMock(side_effect=AssertionError("Unexpected upstream call"))
    monkeypatch.setattr(httpx2, "AsyncClient", partial(httpx2.AsyncClient, transport=httpx2.MockTransport(send)))
    return send


@pytest.fixture(name="limiter", autouse=True)
def fixture_limiter(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Avoid Redis, but keep the real per-user limit identifier."""
    check = AsyncMock()
    monkeypatch.setattr(catalog, "check_endpoint_rate_limit", check)
    return check


@pytest.fixture(name="api")
def fixture_api() -> FastAPI:
    """Mount just the new router under the existing API prefix."""
    app = FastAPI()
    app.include_router(catalog.router, prefix="/api/teaching-workspace")
    return app


@pytest.fixture(name="client")
def fixture_client(api: FastAPI) -> TestClient:
    """Use an authenticated non-student account."""
    api.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=42, role="teacher")
    return TestClient(api)


@pytest.mark.parametrize("url", [f"{_ROOT}?q=slides", _ZIP])
def test_access_and_rate_limit(api: FastAPI, url: str, limiter: AsyncMock, upstream: AsyncMock) -> None:
    """Guests, students and throttled users cannot trigger public network reads."""
    client = TestClient(api)
    assert client.get(url).status_code == 401
    api.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=42, role="student")
    assert client.get(url).status_code == 403
    limiter.assert_not_awaited()
    api.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=42, role="teacher")
    limiter.side_effect = HTTPException(429)
    assert client.get(url).status_code == 429
    assert limiter.await_args is not None
    assert limiter.await_args.args[1] == "user:42"
    assert limiter.await_args.kwargs == {"max_requests": 6 if url == _ZIP else 30, "window_seconds": 60}
    upstream.assert_not_awaited()


@pytest.mark.parametrize("language,keyword,description", [("zh-CN", "设计", "演示文稿"), ("en", "slides", "Deck")])
def test_search(client: TestClient, upstream: AsyncMock, language: str, keyword: str, description: str) -> None:
    """Map only documented public fields and keep user-specific data local."""
    row = {
        "slug": "deck",
        "name": "My Deck",
        "version": "1.0.2",
        "description": "Deck",
        "description_zh": "演示文稿",
        "source": "official",
        "ownerName": "studio",
        "homepage": "private",
    }
    skills = [row, {**row, "slug": "other", "source": "community", "verified": True}, {**row, "version": "latest"}]
    upstream.side_effect = [httpx2.Response(200, json={"code": 0, "data": {"skills": skills}})]
    response = client.get(
        _ROOT,
        params={"q": keyword, "outline": "private"},
        headers={"Authorization": "Bearer private", "Accept-Language": language, "Cookie": "test=private"},
    )
    assert response.status_code == 200
    item = {
        "slug": "deck",
        "name": "My Deck",
        "description": description,
        "publisher": "studio",
        "version": "1.0.2",
        "verified": True,
    }
    assert response.json() == {"items": [item, {**item, "slug": "other", "verified": False}]}
    assert upstream.await_args is not None
    request = upstream.await_args.args[0]
    assert request.method == "GET" and request.content == b""
    assert str(request.url).partition("?")[0] == "https://api.skillhub.cn/api/skills"
    assert dict(request.url.params) == {"keyword": keyword, "pageSize": "20"}
    assert not {"cookie", "authorization", "accept-language", "x-client-user-id"}.intersection(request.headers)


def test_featured(client: TestClient, upstream: AsyncMock) -> None:
    """Opening the marketplace asks SkillHub for the top presentation listings only."""
    row = {
        "slug": "deck",
        "name": "My Deck",
        "version": "1.0.2",
        "description": "Deck",
        "description_zh": "演示文稿",
        "source": "community",
        "ownerName": "studio",
    }
    upstream.side_effect = [httpx2.Response(200, json={"code": 0, "data": {"skills": [row, row]}})]
    response = client.get(_ROOT, headers={"Accept-Language": "zh-CN"})
    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "slug": "deck",
                "name": "My Deck",
                "description": "演示文稿",
                "publisher": "studio",
                "version": "1.0.2",
                "verified": False,
            }
        ]
    }
    assert upstream.await_args is not None
    request = upstream.await_args.args[0]
    assert dict(request.url.params) == {"keyword": "ppt", "pageSize": "10", "sortBy": "score", "order": "desc"}
    assert not {"cookie", "authorization", "accept-language", "x-client-user-id"}.intersection(request.headers)


def test_namespace_selects_the_listed_publisher(client: TestClient, upstream: AsyncMock) -> None:
    """Two real listings can have the same slug and version but different files."""
    rows = [
        {"slug": "deck", "version": "1.0.2", "ownerName": "account", "namespace": {"handle": handle}}
        for handle in ("user_a", "org-b", "invalid/handle")
    ]
    upstream.side_effect = [
        httpx2.Response(200, json={"code": 0, "data": {"skills": rows}}),
        httpx2.Response(200, json=_MANIFEST),
        httpx2.Response(302, headers={"Location": _OBJECT + "SKILL.md"}),
        httpx2.Response(200, content=b"deck"),
    ]
    results = client.get(_ROOT).json()["items"]
    assert [item["publisher"] for item in results] == ["user_a", "org-b"]
    assert results[1]["namespace"] == "org-b"
    assert client.get(_ZIP + "&namespace=org-b").status_code == 200
    for call in upstream.await_args_list[1:3]:
        assert call.args[0].url.params["namespace"] == "org-b"


def test_namespace_never_falls_back_on_wrong_cdn_content(client: TestClient, upstream: AsyncMock) -> None:
    """A shared CDN object for another publisher must never become a successful install."""
    upstream.side_effect = [
        httpx2.Response(200, json={**_MANIFEST, "files": [{**_MAIN, "size": 20_743}]}),
        httpx2.Response(302, headers={"Location": _OBJECT + "SKILL.md"}),
        httpx2.Response(200, content=b"x" * 5916),
    ]
    assert client.get(_ZIP + "&namespace=org-b").status_code == 422
    assert upstream.await_count == 3


@pytest.mark.parametrize(
    "suffix",
    [
        "?q=%20",
        "?q=" + "a" * 101,
        "/deck/download",
        "/deck/download?version=latest",
        "/deck/download?version=1.0.2%26tag=latest",
        "/deck/download?version=1.0.2&namespace=org%2Fother",
        "/deck%40example/download?version=1.0.2",
    ],
)
def test_bad_selection(client: TestClient, upstream: AsyncMock, suffix: str) -> None:
    """Reject blank keywords and require an exact slug plus numeric version."""
    assert client.get(_ROOT + suffix).status_code == 422
    upstream.assert_not_awaited()


@pytest.mark.parametrize("valid_style", [True, False])
def test_filtered_archive(client: TestClient, upstream: AsyncMock, valid_style: bool) -> None:
    """Request only permitted paths and serve byte-identical verified guidance."""
    documents = {
        "SKILL.md": b"# Slides\nDo not run anything.",
        "references/设计.md": "留白".encode(),
        "references/01-内容结构与故事线.md": "结论先行".encode(),
        "references/03-图表与数据可视化.md": "保留单位".encode(),
        "references/04-动画与演示技巧.md": "逐条出现".encode(),
        "references/styles/gold.json": (
            b'{"palette":{"primary":"#112233","accent":"ffaa33","bg_top":"000000","text":"ffffff"}}'
        ),
    }
    if not valid_style:
        documents["references/styles/gold.json"] = b'{"palette":{"primary":"private"}}'
    excluded = [
        ".env",
        "scripts/setup.js",
        "references/other.md",
        "references/styles/index.json",
        "references/design-secret.md",
        "references/styles/config.json",
        "references/styles/API_KEY.json",
        "references/../design.md",
        "references/design.env.md",
        "references/styles/配置.json",
    ]
    files = [
        {"path": path, "size": len(body), "sha256": hashlib.sha256(body).hexdigest()}
        for path, body in documents.items()
    ] + [{"path": path, "size": 30} for path in excluded]

    def send(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "GET" and request.url.scheme == "https"
        assert request.headers["accept-encoding"] == "identity"
        if request.url.host == _HOST:
            assert request.url.params["signed"] == "example"
            return httpx2.Response(200, content=documents[request.url.path.removeprefix("/skills/deck/1.0.2/files/")])
        assert request.url.host == "api.skillhub.cn" and request.url.params["version"] == "1.0.2"
        if request.url.path == "/api/v1/skills/deck/files":
            return httpx2.Response(200, json={"files": files, "count": len(files), "version": "1.0.2"})
        assert request.url.path == "/api/v1/skills/deck/file"
        path = request.url.params["path"]
        return httpx2.Response(
            302,
            headers={
                "Location": _OBJECT + quote(path) + "?signed=example",
                "X-Content-Size": str(len(documents[path])),
                "X-Content-SHA256": hashlib.sha256(documents[path]).hexdigest(),
            },
        )

    upstream.side_effect = send
    response = client.get(_ZIP)
    if not valid_style:
        assert response.status_code == 422
        assert response.json() == {"detail": "Incompatible skill or version"}
        return
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in response.headers["cache-control"]
    assert upstream.await_count == 1 + 2 * len(documents)
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert {name: archive.read(name) for name in archive.namelist()} == documents


@pytest.mark.parametrize(
    "manifest",
    [
        {**_MANIFEST, "version": "2.0.0"},
        {**_MANIFEST, "files": []},
        {**_MANIFEST, "files": [_MAIN, {**_MAIN, "path": "skill.md"}]},
        {**_MANIFEST, "files": [{**_MAIN, "size": 256 * 1024 + 1}]},
        {**_MANIFEST, "files": [_MAIN, *[{"path": f"references/style{i}.md", "size": 256 * 1024} for i in range(8)]]},
        {**_MANIFEST, "files": [_MAIN, *[{"path": f"references/styles/{i}.json", "size": 4} for i in range(49)]]},
        {**_MANIFEST, "files": [_MAIN] * 2049},
    ],
)
def test_invalid_inventory(client: TestClient, upstream: AsyncMock, manifest: dict) -> None:
    """Check declared limits and version before requesting individual documents."""
    upstream.side_effect = [httpx2.Response(200, json=manifest)]
    assert client.get(_ZIP).status_code == 422
    upstream.assert_awaited_once()


@pytest.mark.parametrize(
    "location",
    [
        "https://example.com/SKILL.md",
        "http://127.0.0.1/",
        _OBJECT + "other.md",
        _OBJECT.replace("https", "http") + "SKILL.md",
        _OBJECT.replace(_HOST, _HOST + ".example.com") + "SKILL.md",
        f"https://{_HOST}/skills/101162/other/1.0.2/files/SKILL.md",
        f"https://{_HOST}/skills/abc/deck/1.0.2/files/SKILL.md",
        f"https://{_HOST}/users/deck/1.0.2/files/SKILL.md",
        f"https://{_HOST}/orgs/org-bv6b8qcb/deck/1.0.2/files/other.md",
    ],
)
def test_untrusted_redirect(client: TestClient, upstream: AsyncMock, location: str) -> None:
    """A redirect must target the exact pinned file on the known official bucket."""
    upstream.side_effect = [httpx2.Response(200, json=_MANIFEST), httpx2.Response(302, headers={"location": location})]
    response = client.get(_ZIP)
    assert response.status_code == 502 and location not in response.text
    assert upstream.await_count == 2


@pytest.mark.parametrize(
    "prefix",
    ["skills/deck/1.0.2/files/", "skills/101162/deck/1.0.2/files/", "orgs/org-bv6b8qcb/deck/1.0.2/files/"],
)
def test_official_object_layouts(client: TestClient, upstream: AsyncMock, prefix: str) -> None:
    """SkillHub may place a package under the slug, a numeric id, or an organization folder."""
    body = b"# Deck\nKeep titles short."

    def send(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == _HOST:
            assert request.url.path == f"/{prefix}SKILL.md"
            return httpx2.Response(200, content=body)
        if request.url.path == "/api/v1/skills/deck/files":
            return httpx2.Response(200, json={"files": [{"path": "SKILL.md", "size": len(body)}], "version": "1.0.2"})
        return httpx2.Response(302, headers={"Location": f"https://{_HOST}/{prefix}SKILL.md?signed=example"})

    upstream.side_effect = send
    response = client.get(_ZIP)
    assert response.status_code == 200
    with ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.read("SKILL.md") == body


@pytest.mark.parametrize(
    "metadata,headers,body,status",
    [
        ({"sha256": "1" * 64}, {}, b"deck", 422),
        ({}, {"X-Content-SHA256": "2" * 64}, b"deck", 422),
        ({}, {}, b"abc", 422),
        ({}, {}, b"extra", 502),
        ({}, {}, b"\0abc", 422),
        ({}, {}, b"\xffabc", 422),
        ({}, {}, b"deck", 200),
    ],
)
def test_document_integrity(
    client: TestClient, upstream: AsyncMock, metadata: dict, headers: dict, body: bytes, status: int
) -> None:
    """Honor either digest source and the inventory's exact byte budget."""
    upstream.side_effect = [
        httpx2.Response(200, json={**_MANIFEST, "files": [{**_MAIN, **metadata}]}),
        httpx2.Response(302, headers={"location": _OBJECT + "SKILL.md", **headers}),
        httpx2.Response(200, content=body),
    ]
    assert client.get(_ZIP).status_code == status


def test_no_second_redirect(client: TestClient, upstream: AsyncMock) -> None:
    """Do not let an object store redirect escape the allowlist."""
    upstream.side_effect = [
        httpx2.Response(200, json=_MANIFEST),
        httpx2.Response(302, headers={"location": _OBJECT + "SKILL.md"}),
        httpx2.Response(302, headers={"location": "https://example.com/"}),
    ]
    assert client.get(_ZIP).status_code == 502
    assert upstream.await_count == 3


def test_metadata_budget(client: TestClient, upstream: AsyncMock) -> None:
    """Even valid JSON cannot exceed the metadata read limit."""
    upstream.side_effect = [httpx2.Response(200, json={"code": 0, "data": {"skills": []}, "extra": "x" * (512 * 1024)})]
    assert client.get(_ROOT, params={"q": "design"}).status_code == 502


def test_total_deadline(client: TestClient, upstream: AsyncMock, monkeypatch: pytest.MonkeyPatch) -> None:
    """An overall deadline cancels a stalled request without leaking provider details."""

    async def stalled(_request: httpx2.Request) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(catalog, "_TIME_LIMIT", 0.01)
    upstream.side_effect = stalled
    assert client.get(_ZIP).status_code == 504


@pytest.mark.asyncio
async def test_runtime_keeps_companion_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sandbox package keeps templates, CSS, scripts, and non-topic references."""
    documents = {
        "SKILL.md": b"# Deck rules",
        "viewport-base.css": b"body { color: #111; }",
        "references/scenario-routing.md": b"Pick a classroom scene.",
        "scripts/extract-pptx.py": b"print('extract')\n",
        "scripts/check_env.py": b"print('ok')\n",
        "assets/blank-starter.html": b"<html></html>",
        ".env": b"SECRET=1",
        "secrets.txt": b"hidden!!",
    }

    async def metadata(_client: object, _url: str, _selection: dict[str, str]) -> dict:
        files = [{"path": path, "size": len(body)} for path, body in documents.items()]
        return {"version": "1.0.2", "count": len(files), "files": files}

    async def fetch_bytes(_client: object, _slug: str, _selection: dict[str, str], doc: object) -> bytes:
        path = getattr(doc, "path")
        if not isinstance(path, str):
            raise AssertionError("missing path")
        return documents[path]

    monkeypatch.setattr(runtime, "_metadata", metadata)
    monkeypatch.setattr(runtime, "_fetch_bytes", fetch_bytes)
    payload = await runtime.download_runtime(AsyncMock(), "deck", "1.0.2")
    assert payload is not None
    with ZipFile(io.BytesIO(payload)) as archive:
        assert set(archive.namelist()) == {
            "SKILL.md",
            "viewport-base.css",
            "references/scenario-routing.md",
            "scripts/extract-pptx.py",
            "scripts/check_env.py",
            "assets/blank-starter.html",
        }
