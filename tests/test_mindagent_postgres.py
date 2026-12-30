"""Opt-in integration test: pg_virtualenv -t env MINDAGENT_TEST_PG=1 python -m pytest ..."""

import asyncio
import json
import os
import runpy
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import Connection, event, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from alembic.migration import MigrationContext
from alembic.operations import Operations
from models.domain.auth import User
from routers.api.mindagent import chat, diagrams, ops
from services.mindagent import library, runtime
from services.mindagent.agents import llm_service
from services.mindagent.models import Memory, Source
from services.mindagent.prompts import DEFAULTS, Publish
from services.mindagent.storage import session_scope
from utils.db import rls_context

pytestmark = pytest.mark.skipif(os.getenv("MINDAGENT_TEST_PG") != "1", reason="requires disposable pg_virtualenv")
_REVISION = Path(__file__).resolve().parents[1] / "alembic/versions/rev_0226_mindagent.py"


def _migrate(connection: Connection, action: str) -> None:
    with Operations.context(MigrationContext.configure(connection)):
        runpy.run_path(str(_REVISION))[action]()


def _install(connection: Connection) -> None:
    for statement in (
        "CREATE ROLE ma_test_teacher NOLOGIN",
        "CREATE TABLE organizations (id integer PRIMARY KEY)",
        "CREATE TABLE users (id integer PRIMARY KEY)",
        "INSERT INTO users VALUES (1),(2),(3)",
        "INSERT INTO organizations VALUES (1),(2)",
        "CREATE FUNCTION rls_current_user_id() RETURNS integer LANGUAGE sql AS "
        "$$ SELECT NULLIF(current_setting('app.user_id', true),'')::integer $$",
        "CREATE FUNCTION rls_platform_admin_only() RETURNS boolean LANGUAGE sql AS "
        "$$ SELECT current_setting('app.rls_mode', true) = 'panel_superadmin' $$",
    ):
        connection.execute(text(statement))
    _migrate(connection, "upgrade")
    connection.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ma_test_teacher"))


def _bind(session, _transaction, connection):
    connection.execute(text("SET LOCAL ROLE ma_test_teacher"))
    rls_context.apply_rls_context_sync(connection, rls_context.resolve_rls_context_for_session(session))


async def _provider(**kwargs):
    data = json.loads(kwargs["messages"][-1]["content"])
    if kwargs["request_type"] != "mindagent_diagram":
        assert kwargs.get("response_format") is None
    if kwargs["request_type"] == "mindagent_coordinator":
        action = "create_map" if data["message"] == "make a mind map" else "answer"
        yield {"type": "token", "content": json.dumps({"action": action, "search": "roots", "focus": "lesson"})}
    elif kwargs["request_type"] == "mindagent_diagram":
        assert kwargs["response_format"] == {"type": "json_object"}
        assert '"children"' in data["schema"]
        assert not data["preferences"] and not data["has_map"]
        assert data["history"][-1]["text"].startswith("Example [1]")
        yield {
            "type": "token",
            "content": '{"base_revision":0,"root":{"text":"Roots","children":[{"text":"Absorption"}]}}',
        }
    else:
        assert data["sources"] == [{"label": "[1] Plants (chars 1-5)", "text": "roots"}]
        assert data["preferences"] == ["private instruction"]
        if data["message"] == "How do I draw this map?":
            assert data["has_map"] and data["current_map"][0]["text"] == "Roots"
        yield {"type": "token", "content": "Example [1]"}


async def _check_visibility(teacher: User, outside: User) -> None:
    peer = User(id=2, organization_id=1, role="teacher")
    async with session_scope(teacher) as db:
        await library.remember(db, teacher, library.MemoryInput(subject="science", content="private instruction"))
        await library.ingest_sources(
            db,
            teacher,
            [
                library.SourceInput(title="Plants", content="roots", subject="science", shared=True),
                library.SourceInput(title="Draft", content="private notes"),
            ],
        )
        await db.commit()
    for actor, expected in ((peer, ["Plants"]), (outside, [])):
        async with session_scope(actor) as db:
            assert not list(await db.scalars(select(Memory)))
            assert list(await db.scalars(select(Source.title))) == expected
    key = (await chat.create_conversation(teacher, chat.NewThread(title="Private")))["id"]
    with pytest.raises(HTTPException) as denied:
        await chat.messages(key, peer)
    assert denied.value.status_code == 404
    await chat.remove_conversation(key, teacher)


async def _exercise() -> None:
    teacher = User(id=1, organization_id=1, role="teacher")
    outside = User(id=3, organization_id=2, role="superadmin")
    await _check_visibility(teacher, outside)
    key = (await chat.create_conversation(teacher, chat.NewThread(title="Biology", subject="science")))["id"]
    request = runtime.TurnInput(message="explain plants")
    turn = await runtime.prepare(teacher, key, request)
    with pytest.raises(HTTPException) as busy:
        await runtime.prepare(teacher, key, request)
    assert busy.value.status_code == 409
    release = Publish(base_version=0, templates=DEFAULTS, reason="lesson test")
    await ops.publish(outside, release)
    with pytest.raises(HTTPException) as stale:
        await ops.publish(outside, release)
    assert stale.value.status_code == 409
    assert turn.release.version == 0
    with patch.object(llm_service, "chat_stream", _provider):
        frames = [item async for item in turn.events()]
    assert frames[-1] == runtime.frame({"event": "done"})
    rows = await chat.messages(key, teacher)
    assert len(rows) == 2 and "Plants (chars" in rows[-1]["content"]
    assert (await ops.recent_runs(outside))[0]["status"] == "completed"
    events = await ops.run_events(outside, turn.timeline.run_id)
    assert events[1]["route"]["memory"] and events[1]["route"]["retrieval"]
    assert [item["node"] for item in events if item["status"] == "running" and "route" not in item] == [
        "coordinator",
        "memory",
        "retrieval",
        "teaching",
    ]
    assert "plants" not in json.dumps(events).lower()
    await _review_map(teacher, key)
    await chat.remove_conversation(key, teacher)


async def _review_map(teacher: User, key: str) -> None:
    request = runtime.TurnInput(message="make a mind map", use_memory=False)
    turn = await runtime.prepare(teacher, key, request)
    assert turn.release.version == 1
    with patch.object(llm_service, "chat_stream", _provider):
        frames = [item async for item in turn.events()]
    assert runtime.frame({"event": "proposal"}) in frames
    assert turn.proposal is not None
    assert turn.timeline.events[1]["route"]["action"] == "create_map"
    assert all(item["node"] not in ("memory", "teaching") for item in turn.timeline.events)
    proposal_id = turn.proposal["pending"]["id"]
    revision = diagrams.Revision(revision=0)
    result = await diagrams.resolve(key, proposal_id, "confirm", revision, teacher)
    assert result["nodes"][0]["text"] == "Roots"
    advice = await runtime.prepare(teacher, key, runtime.TurnInput(message="How do I draw this map?"))
    with patch.object(llm_service, "chat_stream", _provider):
        frames = [item async for item in advice.events()]
    assert frames[-1] == runtime.frame({"event": "done"}) and advice.proposal is None
    with pytest.raises(HTTPException) as stale:
        await diagrams.resolve(key, proposal_id, "confirm", revision, teacher)
    assert stale.value.status_code == 409
    assert not (await diagrams.undo(key, diagrams.Revision(revision=1), teacher))["nodes"]


async def _database_test() -> None:
    engine = create_async_engine("postgresql+psycopg://")
    sessions = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(_install)
        with patch.object(rls_context, "open_async_session", sessions):
            await _exercise()
        async with engine.begin() as connection:
            await connection.run_sync(_migrate, "downgrade")
    finally:
        await engine.dispose()


def test_isolated_postgres() -> None:
    """Check the real migration and non-owner RLS in an empty disposable cluster."""
    assert os.environ["PGPORT"] != "5432" and os.environ.get("PGHOST") in ("localhost", "127.0.0.1")
    event.listen(Session, "after_begin", _bind)
    try:
        asyncio.run(_database_test())
    finally:
        event.remove(Session, "after_begin", _bind)
