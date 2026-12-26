"""Per-account skill environment values and MCP connectors."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4

import httpx2
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from models.domain.auth import User
from models.domain.messages import get_request_language
from services.features import teaching_connector_catalog as connector_catalog
from services.features.teaching_connector_catalog import CatalogUnavailable
from services.features.teaching_mcp_connector import (
    MAX_CONNECTORS,
    seal_connector_token,
    validated_connector_url,
)
from services.features.teaching_skill_env import (
    merge_skill_env,
    missing_skill_env,
    public_skill_env,
    required_skills_env,
)
from services.features.teaching_skill_package import MAX_SKILL_PACKAGE_BYTES
from services.features.teaching_workspace import ITEM_PATTERN, SKILL_ENV_BYTES, Collection, Summary, WorkspaceFiles
from services.features.teaching_workspace_secret import open_workspace_map, seal_workspace_map
from utils.auth import get_current_user

from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from .teaching_workspace import Files, ItemId, Page, PageQuery, locked_workspace

router = APIRouter()
_CONNECTOR_BYTES = 8 * 1024
_UPLOAD_BYTES = 64 * 1024
_CATALOG_TIMEOUT = 20.0


class SkillEnvWrite(BaseModel):
    """Teacher-supplied skill environment values. Empty strings delete a name."""

    model_config = ConfigDict(extra="forbid")
    values: dict[str, str] = Field(default_factory=dict)


class SkillEnvView(BaseModel):
    """Saved names only. Secret values never leave the account store."""

    saved: list[str]


class SkillEnvNeeded(BaseModel):
    """Required names for the selected skills, plus any still missing."""

    required: list[str]
    missing: list[str]
    saved: list[str]


class ConnectorWrite(BaseModel):
    """One WorkBuddy-style MCP connector. The token is write-only."""

    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=8, max_length=500)
    token: str = Field(default="", max_length=4096)


class ConnectorSummary(Summary):
    """Public connector fields. The sealed token stays in storage."""

    name: str
    url: str
    has_token: bool


def _connector_summary(raw: bytes) -> ConnectorSummary:
    return ConnectorSummary.model_validate_json(raw)


CONNECTORS = Collection[ConnectorSummary](
    "connectors",
    _CONNECTOR_BYTES,
    _connector_summary,
    TypeAdapter(list[ConnectorSummary]),
)


def connector_record(raw: bytes) -> dict[str, str] | None:
    """Return url and sealed token for a stored connector."""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    url = payload.get("url")
    token = payload.get("token")
    if not isinstance(url, str) or not validated_connector_url(url):
        return None
    return {"url": url, "token": token if isinstance(token, str) else ""}


LockedConnectors = Annotated[WorkspaceFiles, Depends(locked_workspace(CONNECTORS.name))]
LockedEnv = Annotated[WorkspaceFiles, Depends(locked_workspace("secrets"))]


@router.get("/skill-env")
def read_skill_env(files: Files) -> SkillEnvView:
    """List saved skill environment names for this account."""
    saved = open_workspace_map(files.read_skill_env())
    return SkillEnvView(saved=public_skill_env(saved))


@router.get("/skill-env/needed")
def needed_skill_env(files: Files, skill_ids: Annotated[str, Query(max_length=110)] = "") -> SkillEnvNeeded:
    """Return missing environment names for the selected installed skills."""
    ids = skill_ids.split(",") if skill_ids else []
    if any(not re.fullmatch(ITEM_PATTERN, item_id) for item_id in ids):
        raise HTTPException(status_code=422, detail="Invalid skill IDs")
    saved = open_workspace_map(files.read_skill_env())
    required = required_skills_env(files.read_package(item_id, MAX_SKILL_PACKAGE_BYTES) for item_id in ids)
    return SkillEnvNeeded(
        required=required,
        missing=missing_skill_env(required, saved),
        saved=public_skill_env(saved),
    )


@router.put("/skill-env")
def write_skill_env(body: SkillEnvWrite, files: LockedEnv) -> SkillEnvView:
    """Merge skill environment values into this account's sealed store."""
    with files.writing("secrets"):
        try:
            merged = merge_skill_env(open_workspace_map(files.read_skill_env()), body.values)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid skill environment") from exc
        sealed = seal_workspace_map(merged)
        if len(sealed) > SKILL_ENV_BYTES:
            raise HTTPException(status_code=413, detail="Skill environment too large")
        files.write_skill_env(sealed)
    return SkillEnvView(saved=public_skill_env(merged))


@asynccontextmanager
async def _catalog_client(request: Request, user: User) -> AsyncIterator[httpx2.AsyncClient]:
    await check_endpoint_rate_limit(
        "teaching_connector_search",
        get_rate_limit_identifier(user, request),
        max_requests=30,
        window_seconds=60,
    )
    try:
        async with (
            asyncio.timeout(_CATALOG_TIMEOUT),
            httpx2.AsyncClient(
                timeout=httpx2.Timeout(6.0, connect=3.0),
                headers={"Accept-Encoding": "identity"},
                follow_redirects=False,
                trust_env=False,
            ) as client,
        ):
            yield client
    except (TimeoutError, httpx2.TimeoutException) as exc:
        raise HTTPException(status_code=504, detail="Connector catalog timed out") from exc
    except (ValueError, RecursionError) as exc:
        raise HTTPException(status_code=502, detail="Invalid connector catalog response") from exc
    except (CatalogUnavailable, httpx2.HTTPError, httpx2.InvalidURL, OSError) as exc:
        raise HTTPException(status_code=502, detail="Connector catalog unavailable") from exc


def _write_connector(files: WorkspaceFiles, item_id: str, body: ConnectorWrite) -> ConnectorSummary:
    url = validated_connector_url(body.url)
    if not url:
        raise HTTPException(status_code=422, detail="Invalid connector URL")
    existing = files.read(CONNECTORS, item_id, _CONNECTOR_BYTES)
    previous = connector_record(existing) if existing else None
    token = seal_connector_token(body.token)
    if not token and previous and previous["url"] == url:
        token = previous["token"]
    item = ConnectorSummary(id=item_id, name=body.name.strip(), url=url, has_token=bool(token))
    payload = {**item.model_dump(), "token": token}
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    if len(raw) > _CONNECTOR_BYTES:
        raise HTTPException(status_code=413, detail="Connector record too large")
    files.replace(CONNECTORS, item_id, raw)
    return item


def connector_records(files: WorkspaceFiles, ids: list[str]) -> list[dict[str, str]]:
    """Read committed records without rebuilding the summary index outside its lock."""
    records = []
    for item_id in ids:
        raw = files.read(CONNECTORS, item_id, _CONNECTOR_BYTES)
        record = connector_record(raw) if raw else None
        if record is not None:
            records.append(record)
    return records


@router.get("/connectors")
def list_connectors(files: LockedConnectors, query: Annotated[PageQuery, Query()]) -> Page[ConnectorSummary]:
    """List this account's MCP connectors without tokens."""
    needle = query.q.strip().casefold()
    items = [item for item in files.summaries(CONNECTORS) if needle in item.name.casefold()]
    items.sort(key=lambda item: (item.name.casefold(), item.id))
    return Page[ConnectorSummary](items=items[query.offset : query.offset + query.limit], total=len(items))


@router.get("/connectors/catalog")
async def list_connector_catalog(
    request: Request,
    response: Response,
    keyword: Annotated[str | None, Query(alias="q", max_length=100)] = None,
    page_number: Annotated[int, Query(alias="page", ge=1, le=6)] = 1,
    current_user: User = Depends(get_current_user),
) -> connector_catalog.CatalogPage:
    """Search ModelScope MCP listings, or return featured education listings when no query is sent."""
    language = get_request_language(request.headers.get("X-Language"), request.headers.get("Accept-Language"))
    chinese = language.startswith("zh")
    response.headers["Cache-Control"] = "private, no-store"
    term = keyword.strip() if keyword else ""
    async with _catalog_client(request, current_user) as client:
        if term:
            return await connector_catalog.search(client, term, chinese, page_number)
        if page_number == 1:
            return await connector_catalog.featured(client, chinese)
        return await connector_catalog.search(client, "", chinese, page_number - 1)


@router.post("/connectors/upload")
def upload_connectors(
    files: LockedConnectors, upload: Annotated[UploadFile, File()]
) -> dict[str, list[ConnectorSummary]]:
    """Install connectors from an uploaded JSON file. Tokens in the file are ignored."""
    raw = upload.file.read(_UPLOAD_BYTES + 1)
    try:
        drafts = connector_catalog.parse_upload(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid connector file") from exc
    saved: list[ConnectorSummary] = []
    with files.writing(CONNECTORS):
        ids = list(files.record_ids(CONNECTORS))
        installed = {record["url"] for record in connector_records(files, ids)}
        additions = [draft for draft in drafts if draft.url not in installed]
        if len(ids) + len(additions) > MAX_CONNECTORS:
            raise HTTPException(status_code=409, detail="Too many connectors")
        for draft in additions:
            item = _write_connector(files, str(uuid4()), ConnectorWrite(name=draft.name, url=draft.url))
            saved.append(item)
    return {"items": saved}


@router.put("/connectors/{item_id}")
def save_connector(item_id: ItemId, body: ConnectorWrite, files: LockedConnectors) -> ConnectorSummary:
    """An empty token keeps the previous secret only for the same endpoint."""
    with files.writing(CONNECTORS):
        ids = list(files.record_ids(CONNECTORS))
        if item_id not in ids and len(ids) >= MAX_CONNECTORS:
            raise HTTPException(status_code=409, detail="Too many connectors")
        return _write_connector(files, item_id, body)


@router.delete("/connectors/{item_id}", status_code=204)
def delete_connector(item_id: ItemId, files: LockedConnectors) -> None:
    """Remove one MCP connector from this account."""
    with files.writing(CONNECTORS):
        if files.summary(CONNECTORS, item_id) is None:
            raise HTTPException(status_code=404, detail="Connector not found")
        files.replace(CONNECTORS, item_id, None)
