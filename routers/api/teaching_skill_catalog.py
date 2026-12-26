"""Authenticated, read-only access to teaching design guidance from Tencent SkillHub."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx2
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response

from models.domain.auth import User
from models.domain.messages import get_request_language
from services.features import teaching_skill_catalog as catalog
from utils.auth import get_current_user
from utils.auth.roles import is_student

from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

router = APIRouter(prefix="/interactive-pages/catalog", tags=["interactive-pages"])
_TIME_LIMIT = 20.0


@asynccontextmanager
async def _client(request: Request, user: User, *, download: bool) -> AsyncIterator[httpx2.AsyncClient]:
    if is_student(user):
        raise HTTPException(status_code=403, detail="Student access denied")
    await check_endpoint_rate_limit(
        "teaching_skill_download" if download else "teaching_skill_search",
        get_rate_limit_identifier(user, request),
        max_requests=6 if download else 30,
        window_seconds=60,
    )
    try:
        async with (
            asyncio.timeout(_TIME_LIMIT),
            httpx2.AsyncClient(
                timeout=httpx2.Timeout(6.0, connect=3.0),
                headers={"Accept-Encoding": "identity"},
                follow_redirects=False,
                trust_env=False,
            ) as client,
        ):
            yield client
    except (TimeoutError, httpx2.TimeoutException) as exc:
        raise HTTPException(status_code=504, detail="Skill catalog timed out") from exc
    except (ValueError, RecursionError) as exc:
        if download:
            raise HTTPException(status_code=422, detail="Incompatible skill or version") from exc
        raise HTTPException(status_code=502, detail="Invalid skill catalog response") from exc
    except (catalog.CatalogUnavailable, httpx2.HTTPError, httpx2.InvalidURL, OSError) as exc:
        raise HTTPException(status_code=502, detail="Skill catalog unavailable") from exc


@router.get("", response_model_exclude_none=True)
async def search_catalog(
    request: Request,
    response: Response,
    keyword: Annotated[str | None, Query(alias="q", max_length=100, pattern=r"\S")] = None,
    current_user: User = Depends(get_current_user),
) -> dict[str, list[catalog.CatalogItem]]:
    """Search public listings, or return the top presentation skills when no query is sent."""
    language = get_request_language(request.headers.get("X-Language"), request.headers.get("Accept-Language"))
    response.headers["Cache-Control"] = "private, no-store"
    chinese = language.startswith("zh")
    async with _client(request, current_user, download=False) as client:
        items = (
            await catalog.search(client, keyword.strip(), chinese)
            if keyword is not None
            else await catalog.featured(client, chinese)
        )
        return {"items": items}


@router.get("/{slug}/download", response_class=Response, responses={200: {"content": {"application/zip": {}}}})
async def download_skill(
    request: Request,
    slug: Annotated[str, Path(max_length=128, pattern=catalog.SLUG_PATTERN)],
    version: Annotated[str, Query(max_length=64, pattern=catalog.VERSION_PATTERN)],
    namespace: Annotated[str | None, Query(pattern=catalog.NAMESPACE_PATTERN)] = None,
    current_user: User = Depends(get_current_user),
) -> Response:
    """Return only the selected version's compatible presentation documents."""
    async with _client(request, current_user, download=True) as client:
        archive = await catalog.download(client, slug, version, namespace)
    return Response(
        archive,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{slug}-{version}.zip"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
