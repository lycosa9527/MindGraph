"""Read public Tencent SkillHub metadata and rebuild guidance or runtime skill archives."""

import asyncio
import hashlib
import io
import json
import re
from itertools import batched
from urllib.parse import unquote
from zipfile import ZipFile

import httpx2
from pydantic import BaseModel, Field, ValidationError

from services.features.teaching_skill_package import skill_file_suffix_allowed

_API = "https://api.skillhub.cn/api"
_CDN_ORIGIN = "https://skillhub-1388575217.cos.accelerate.myqcloud.com/"
_CDN_OBJECT = re.compile(
    r"^(?:skills/(?:[0-9]+/)?|orgs/[A-Za-z0-9][A-Za-z0-9-]*/)"
    r"(?P<slug>[^/]+)/(?P<version>[^/]+)/files/(?P<path>.+)$"
)
_MAX_METADATA = 512 * 1024
_MAX_DOCUMENT = 256 * 1024
_MAX_TOTAL = 2 * 1024 * 1024
_PAGE_SIZE = 20
_FEATURED_SIZE = 10
_FEATURED_KEYWORD = "ppt"
SLUG_PATTERN = r"^[a-zA-Z0-9][a-zA-Z0-9_-]*(?:\.[a-zA-Z0-9_-]+)*$"
NAMESPACE_PATTERN = r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,159}$"
VERSION_PATTERN = r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"

# Keep the selection order and budgets aligned with interactivePages/skillImport.ts.
_PRIVATE = re.compile(
    r"secrets?|credentials?|configs?|configuration|settings|passwords?|api[-_]?key|密钥|密码|配置"
    r"|(?:^|[./_-])(?:env|tokens?|keys?|auth)(?:[./_-]|$)"
)
_TOPICS = (
    r"design|visual|设计",
    r"layout|版式|布局",
    r"generat|生成",
    r"style|theme|风格",
    r"typograph|fonts?|color|palette|字体|配色",
    r"slides?|story|critique|animation|motion|故事|动画|图表|可视化|互动",
)


class CatalogItem(BaseModel):
    """Public search metadata; official provenance is not a content safety assessment."""

    slug: str
    name: str
    description: str
    publisher: str
    version: str
    verified: bool
    namespace: str | None = None


class _Document(BaseModel):
    path: str = Field(max_length=512)
    size: int = Field(strict=True, gt=0, le=_MAX_DOCUMENT)
    sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")


_MAX_RUNTIME_FILE = 1024 * 1024
_MAX_RUNTIME_TOTAL = 8 * 1024 * 1024
_MAX_RUNTIME_FILES = 256
_RUNTIME_PRIVATE = re.compile(
    r"(?:^|/)(?:secrets?|credentials?|passwords?|密钥|密码)(?:[./_-]|$)"
    r"|(?:^|/)(?:api[-_]?keys?|tokens?)(?:[./_-]|$)"
    r"|(?:^|/)\.env(?:$|[./_-])"
)


class _RuntimeDocument(BaseModel):
    path: str = Field(max_length=512)
    size: int = Field(strict=True, gt=0, le=_MAX_RUNTIME_FILE)
    sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")


class CatalogUnavailable(Exception):
    """An upstream response did not satisfy the official transport or API contract."""


async def _read(response: httpx2.Response, limit: int) -> bytes:
    """Bound even chunked responses and refuse transparent decompression."""
    if response.status_code != 200 or response.headers.get("content-encoding", "identity").lower() != "identity":
        raise CatalogUnavailable
    data = bytearray()
    async for chunk in response.aiter_bytes():
        if len(data) + len(chunk) > limit:
            raise CatalogUnavailable
        data.extend(chunk)
    return bytes(data)


async def _metadata(client: httpx2.AsyncClient, url: str, params: dict[str, str]) -> dict:
    async with client.stream("GET", url, params=params) as response:
        if response.status_code == 404:
            raise ValueError("Version not available")
        raw = await _read(response, _MAX_METADATA)
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise CatalogUnavailable
    return payload


def _text(row: dict, key: str) -> str:
    value = row.get(key)
    return value.strip().encode("utf-8", "replace").decode() if isinstance(value, str) else ""


def _items(rows: list[object], chinese: bool, limit: int) -> list[CatalogItem]:
    items: list[CatalogItem] = []
    seen: set[tuple[str, str, str]] = set()
    for row in rows:
        if len(items) >= limit:
            break
        if not isinstance(row, dict):
            continue
        slug, version = _text(row, "slug"), _text(row, "version")
        if len(slug) > 128 or not re.fullmatch(SLUG_PATTERN, slug):
            continue
        if len(version) > 64 or not re.fullmatch(VERSION_PATTERN, version):
            continue
        # A public slug and version can belong to multiple publishers. The
        # namespace handle (not the account display name) selects the package.
        namespace = row.get("namespace")
        handle = _text(namespace, "handle") if isinstance(namespace, dict) else ""
        if namespace is not None and not re.fullmatch(NAMESPACE_PATTERN, handle):
            continue
        publisher = handle or _text(row, "ownerName")[:160]
        identity = (slug, version, publisher)
        if identity in seen:
            continue
        seen.add(identity)
        description = _text(row, "description_zh" if chinese else "description")
        items.append(
            CatalogItem(
                slug=slug,
                name=(_text(row, "name") or slug)[:160],
                description=(description or _text(row, "description") or _text(row, "description_zh"))[:1000],
                publisher=publisher,
                namespace=handle or None,
                version=version,
                verified=row.get("source") == "official",
            )
        )
    return items


async def _listings(client: httpx2.AsyncClient, params: dict[str, str], chinese: bool, limit: int) -> list[CatalogItem]:
    payload = await _metadata(client, f"{_API}/skills", params)
    data = payload.get("data")
    if payload.get("code") != 0 or not isinstance(data, dict) or not isinstance(data.get("skills"), list):
        raise CatalogUnavailable
    return _items(data["skills"], chinese, limit)


async def search(client: httpx2.AsyncClient, keyword: str, chinese: bool) -> list[CatalogItem]:
    """Send only the explicit keyword; localize descriptions after the read."""
    params = {"keyword": keyword, "pageSize": str(_PAGE_SIZE)}
    return await _listings(client, params, chinese, _PAGE_SIZE)


async def featured(client: httpx2.AsyncClient, chinese: bool) -> list[CatalogItem]:
    """Return the top presentation listings when the marketplace opens without a query."""
    return await _listings(
        client,
        {"keyword": _FEATURED_KEYWORD, "pageSize": str(_FEATURED_SIZE), "sortBy": "score", "order": "desc"},
        chinese,
        _FEATURED_SIZE,
    )


def _select(manifest: dict, version: str) -> list[_Document]:
    files = manifest.get("files")
    if manifest.get("version") != version or not isinstance(files, list) or len(files) > 2048:
        raise ValueError("Invalid version or inventory")
    if manifest.get("count", len(files)) != len(files):
        raise ValueError("Incomplete inventory")
    selected: dict[str, dict] = {}
    references: list[tuple[int, str]] = []
    styles: list[str] = []
    for entry in files:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError("Invalid inventory")
        path = entry["path"].lower()
        if len(path) > 512 or _PRIVATE.search(path):
            continue
        if re.fullmatch(r"references/[\w-]+\.md", path):
            priority = next((i for i, topic in enumerate(_TOPICS) if re.search(topic, path)), None)
            if priority is None:
                continue
            references.append((priority, path))
        elif re.fullmatch(r"references/styles/(?!index\.json$)[\w-]+\.json", path):
            styles.append(path)
        elif path != "skill.md":
            continue
        if path in selected:
            raise ValueError("Ambiguous document")
        selected[path] = entry
    if "skill.md" not in selected or len(styles) > 48:
        raise ValueError("Unsupported skill")
    names = ["skill.md", *(path for _, path in sorted(references)[:10]), *sorted(styles)]
    documents = [_Document.model_validate(selected[name]) for name in names]
    if sum(doc.size for doc in documents) > _MAX_TOTAL:
        raise ValueError("Skill too large")
    return documents


def _validate_document(path: str, body: bytes) -> None:
    text = body.decode("utf-8-sig").strip()
    if "\0" in text:
        raise ValueError("Binary document")
    if path.lower().endswith(".md"):
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if not re.sub(r"^---[ \t]*\n.*?\n---[ \t]*(?:\n|$)", "", text, count=1, flags=re.DOTALL).strip():
            raise ValueError("Empty document")
        return
    style = json.loads(text)
    if not isinstance(style, dict) or not isinstance(style.get("palette"), dict):
        raise ValueError("Missing palette")
    palette = style["palette"]
    for key in ("primary", "accent", "background", "text"):
        color = palette.get(key)
        if key == "background" and color is None:
            color = palette.get("bg_top")
        if not isinstance(color, str) or not re.fullmatch(r"#?[0-9A-Fa-f]{6}", color.strip()):
            raise ValueError("Invalid color")
    rules = style.get("rules")
    if rules is not None and (not isinstance(rules, list) or not all(isinstance(rule, str) for rule in rules)):
        raise ValueError("Invalid style rules")


def _official_object(location: str, slug: str, version: str, path: str) -> bool:
    """Accept only the pinned SkillHub bucket layouts for this exact document."""
    if "#" in location or not location.startswith(_CDN_ORIGIN):
        return False
    object_path = unquote(location[len(_CDN_ORIGIN) :].split("?", 1)[0])
    if ".." in object_path.split("/"):
        return False
    matched = _CDN_OBJECT.fullmatch(object_path)
    return bool(
        matched
        and matched.group("slug") == slug
        and matched.group("version") == version
        and matched.group("path") == path
    )


async def _fetch_bytes(
    client: httpx2.AsyncClient, slug: str, selection: dict[str, str], doc: _Document | _RuntimeDocument
) -> bytes:
    params = {**selection, "path": doc.path}
    async with client.stream("GET", f"{_API}/v1/skills/{slug}/file", params=params) as response:
        location = response.headers.get("location", "")
        if response.status_code != 302 or not _official_object(location, slug, selection["version"], doc.path):
            raise CatalogUnavailable
        digest = response.headers.get("x-content-sha256")
        if response.headers.get("x-content-size", str(doc.size)) != str(doc.size):
            raise ValueError("Size mismatch")
    async with client.stream("GET", location) as response:
        body = await _read(response, doc.size)
    actual = hashlib.sha256(body).hexdigest()
    if len(body) != doc.size or any(value is not None and actual != value.lower() for value in (doc.sha256, digest)):
        raise ValueError("Document mismatch")
    return body


async def _fetch(client: httpx2.AsyncClient, slug: str, selection: dict[str, str], doc: _Document) -> bytes:
    body = await _fetch_bytes(client, slug, selection, doc)
    _validate_document(doc.path, body)
    return body


def _select_runtime(manifest: dict, version: str) -> list[_RuntimeDocument]:
    """Keep the Agent Skills tree: instructions, references, scripts, assets, and templates."""
    files = manifest.get("files")
    if manifest.get("version") != version or not isinstance(files, list) or len(files) > 2048:
        raise ValueError("Invalid version or inventory")
    if manifest.get("count", len(files)) != len(files):
        raise ValueError("Incomplete inventory")
    selected: list[_RuntimeDocument] = []
    seen: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError("Invalid inventory")
        path = entry["path"]
        lowered = path.lower()
        if len(path) > 512 or _RUNTIME_PRIVATE.search(lowered) or not skill_file_suffix_allowed(path):
            continue
        if any(part.startswith(".") for part in path.replace("\\", "/").split("/")):
            continue
        if path in seen:
            raise ValueError("Ambiguous document")
        seen.add(path)
        try:
            selected.append(_RuntimeDocument.model_validate(entry))
        except ValidationError:
            if lowered.endswith("skill.md"):
                raise ValueError("Skill too large") from None
            seen.remove(path)
    if not any(doc.path.lower().endswith("skill.md") for doc in selected):
        return []
    if sum(doc.size for doc in selected) > _MAX_RUNTIME_TOTAL or len(selected) > _MAX_RUNTIME_FILES:
        raise ValueError("Skill too large")
    return selected


def _validate_runtime(path: str, body: bytes) -> None:
    text = body.decode("utf-8-sig")
    if "\0" in text:
        raise ValueError("Binary document")
    if path.lower().endswith(".json"):
        json.loads(text)


async def download(client: httpx2.AsyncClient, slug: str, version: str, namespace: str | None = None) -> bytes:
    """Build a stored ZIP from validated files. Never download or extract an upstream archive."""
    if not re.fullmatch(SLUG_PATTERN, slug) or not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError("Invalid selection")
    selection = {"version": version}
    if namespace is not None:
        if not re.fullmatch(NAMESPACE_PATTERN, namespace):
            raise ValueError("Invalid namespace")
        selection["namespace"] = namespace
    manifest = await _metadata(client, f"{_API}/v1/skills/{slug}/files", selection)
    documents = _select(manifest, version)
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        for batch in batched(documents, 4):
            results = await asyncio.gather(
                *(_fetch(client, slug, selection, doc) for doc in batch), return_exceptions=True
            )
            for doc, body in zip(batch, results, strict=True):
                if isinstance(body, BaseException):
                    raise body
                archive.writestr(doc.path, body)
    return output.getvalue()


async def download_runtime(
    client: httpx2.AsyncClient, slug: str, version: str, namespace: str | None = None
) -> bytes | None:
    """Build a private ZIP of the skill tree the session sandbox can read and run."""
    if not re.fullmatch(SLUG_PATTERN, slug) or not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError("Invalid selection")
    selection = {"version": version}
    if namespace is not None:
        if not re.fullmatch(NAMESPACE_PATTERN, namespace):
            raise ValueError("Invalid namespace")
        selection["namespace"] = namespace
    manifest = await _metadata(client, f"{_API}/v1/skills/{slug}/files", selection)
    documents = _select_runtime(manifest, version)
    if not documents:
        return None
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        for batch in batched(documents, 4):
            results = await asyncio.gather(
                *(_fetch_bytes(client, slug, selection, doc) for doc in batch), return_exceptions=True
            )
            for doc, body in zip(batch, results, strict=True):
                if isinstance(body, BaseException):
                    raise body
                _validate_runtime(doc.path, body)
                archive.writestr(doc.path, body)
    return output.getvalue()
