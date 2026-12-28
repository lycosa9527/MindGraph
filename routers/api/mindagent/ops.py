"""Superadmin-only trace inspection, isolated comparisons and prompt releases."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from models.domain.auth import User
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from routers.auth.dependencies import require_superadmin
from services.mindagent.agents import MODEL, Specialist
from services.mindagent.diagrams import diagram_context
from services.mindagent.models import Release, Run, now
from services.mindagent.prompts import Comparison, Publish, active_release, initial_release
from services.mindagent.runtime import frame
from services.mindagent.skills import MAPS, TEACHING
from services.utils.error_types import LLM_CALL_FAILURES
from utils.db.rls_context import RlsContext, rls_async_session

router = APIRouter(prefix="/ops")
Admin = Annotated[User, Depends(require_superadmin)]


def _panel(user: User):
    return rls_async_session(RlsContext.panel_superadmin(user))


def _release(row: Release) -> dict:
    return {
        "version": row.version,
        "templates": row.templates,
        "reason": row.reason,
        "created_at": row.created_at.isoformat(),
    }


@router.get("/cluster", dependencies=[Depends(require_superadmin)])
async def cluster() -> dict:
    """Describe the live runtime contracts without returning prompts or private inputs."""
    return {
        "model": MODEL,
        "agents": {
            "coordinator": [],
            "teaching": [{"id": key, "en": value.en, "zh": value.zh} for key, value in TEACHING.items()],
            "diagram": [{"id": key, "en": value.en, "zh": value.zh} for key, value in MAPS.items()],
        },
        "services": ["memory", "retrieval"],
    }


@router.get("/releases")
async def releases(user: Admin) -> list[dict]:
    """List immutable unfilled prompt bundles, newest first."""
    async with _panel(user) as db:
        rows = await db.scalars(select(Release).order_by(Release.version.desc()))
        return [_release(row) for row in rows] + [_release(initial_release())]


@router.post("/publish")
async def publish(user: Admin, body: Publish) -> dict:
    """Rollback is a fresh release. The primary key serializes competing publishers."""
    async with _panel(user) as db:
        current = await active_release(db)
        if current.version != body.base_version:
            raise HTTPException(409, "The active release changed; review the latest version")
        row = Release(version=body.base_version + 1, templates=body.templates, reason=body.reason, author_id=user.id)
        db.add(row)
        try:
            await db.flush()
            result = _release(row)
            await db.commit()
        except IntegrityError as exc:
            raise HTTPException(409, "Concurrent publication; refresh releases") from exc
        return result


@router.post("/test")
async def compare(user: Admin, body: Comparison, request: Request) -> dict:
    """Run two metered model calls, with no retrieval, teacher context or write tools."""
    await check_endpoint_rate_limit(
        "mindagent_test", get_rate_limit_identifier(user, request), max_requests=6, window_seconds=60
    )
    async with _panel(user) as db:
        template = (await active_release(db)).templates[body.node]
    data: dict = {"message": body.case, "language": "match request"}
    skill = None
    if body.node == "diagram":
        data["schema"] = diagram_context({})
        skill = MAPS["create_map"]
    elif body.node == "teaching":
        data["focus"] = body.focus
        skill = TEACHING[body.focus]
    try:
        async with asyncio.timeout(120):
            active = await Specialist(user, body.node, template, skill=skill).complete(data)
            draft = await Specialist(user, body.node, body.template, skill=skill).complete(data)
    except LLM_CALL_FAILURES as exc:
        raise HTTPException(502, "Comparison unavailable") from exc
    return {"active": active, "draft": draft}


def _status(run: Run) -> str:
    if run.status == "running" and run.started_at < now() - timedelta(minutes=4):
        return "failed"
    return run.status


@router.get("/runs")
async def recent_runs(user: Admin) -> list[dict]:
    """Return recent runs without user IDs, thread IDs or private input."""
    async with _panel(user) as db:
        query = select(Run).where(Run.started_at >= now() - timedelta(days=14))
        rows = await db.scalars(query.order_by(Run.started_at.desc()).limit(100))
        return [
            {"id": row.id, "started_at": row.started_at.isoformat(), "status": _status(row), "version": row.version}
            for row in rows
        ]


async def _lookup(user: User, run_id: str) -> Run:
    async with _panel(user) as db:
        run = await db.get(Run, run_id)
        if run is None or run.started_at < now() - timedelta(days=14):
            raise HTTPException(404, "Run not found")
        return run


@router.get("/runs/{run_id}/events")
async def run_events(user: Admin, run_id: str) -> list[dict]:
    """Replay the recorded sequence without issuing any model or tool calls."""
    return (await _lookup(user, run_id)).events


@router.get("/runs/{run_id}/stream")
async def watch(user: Admin, run_id: str, after: Annotated[int, Query(ge=0)] = 0) -> StreamingResponse:
    """Use durable snapshots so reconnects can land on a different API worker."""
    initial = await _lookup(user, run_id)

    async def updates() -> AsyncIterator[str]:
        cursor = after
        current = initial
        while True:
            for event in current.events:
                if event["seq"] > cursor:
                    cursor = event["seq"]
                    yield frame(event)
            if _status(current) != "running":
                return
            await asyncio.sleep(0.8)
            current = await _lookup(user, run_id)

    return StreamingResponse(
        updates(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    )
