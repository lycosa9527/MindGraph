"""Offline tests for the MindAgent map protocol, review lifecycle and private endpoints."""

from collections.abc import AsyncIterator
from contextlib import nullcontext
from copy import deepcopy
import json

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
import pytest_asyncio
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Base, User
from routers.api.mindagent import diagrams as routes
from services.mindagent import diagrams
from services.mindagent.models import Thread

PATH = "/threads/ours/diagram"
TREE = {
    "text": "Weather",
    "children": [{"text": "Rain", "children": [{"text": "Storm"}]}, {"text": "Wind"}],
}
INITIAL = [
    {"op": "add", "id": "root", "parent": None, "text": "Weather"},
    {"op": "add", "id": "rain", "parent": "root", "text": "Rain"},
    {"op": "add", "id": "storm", "parent": "rain", "text": "Storm"},
    {"op": "add", "id": "wind", "parent": "root", "text": "Wind"},
]


def _confirm(state: dict) -> dict:
    return diagrams.decide(state, state["revision"], state["pending"]["id"], confirm=True)


def _initial() -> dict:
    return _confirm(diagrams.stage({}, 0, INITIAL))


def test_model_response_and_preview_are_separate_from_confirmed_nodes() -> None:
    """A model or caller cannot mutate the stored edits via a shared input reference."""
    response = json.dumps({"base_revision": 0, "root": TREE})
    preview = diagrams.propose({}, f"```json\n{response}\n```")
    assert not preview["nodes"]
    assert len(preview["pending"]["diff"]) == 4
    assert [(item["id"], item["parent"]) for item in preview["pending"]["nodes"]] == [
        ("root", None),
        ("n1", "root"),
        ("n2", "n1"),
        ("n3", "root"),
    ]
    assert "Weather" not in diagrams.diagram_context(preview)
    with pytest.raises(diagrams.DiagramConflict):
        diagrams.native_spec(preview, 0)
    confirmed = _confirm(preview)
    assert "pending" not in confirmed
    assert "pending" in preview
    assert '"revision":1' in diagrams.diagram_context(confirmed)
    edits = [
        {"op": "rename", "id": "n2", "text": "  雷暴  "},
        {"op": "move", "id": "n2", "parent": "n3"},
        {"op": "delete", "id": "n1"},
    ]
    staged = diagrams.propose(confirmed, json.dumps({"base_revision": 1, "operations": edits}))
    edits[0]["text"] = "Changed"
    assert staged["nodes"] == confirmed["nodes"]
    assert len(staged["pending"]["diff"]) == 2
    assert diagrams.native_spec(staged, 1) == diagrams.native_spec(confirmed, 1)
    updated = _confirm(staged)
    assert diagrams.native_spec(updated, 2) == {
        "type": "mind_map",
        "topic": "Weather",
        "children": [{"text": "Wind", "children": [{"text": "雷暴", "children": []}]}],
    }
    assert "Rain" not in diagrams.diagram_context(updated)
    assert "nodes" not in diagrams.review(updated)["history"][0]
    restored = diagrams.undo(updated, 2)
    assert restored["nodes"] == confirmed["nodes"]
    assert restored["revision"] == 3
    with pytest.raises(diagrams.DiagramConflict):
        diagrams.propose(restored, json.dumps({"base_revision": 1, "operations": edits}))
    empty = diagrams.undo(restored, 3)
    with pytest.raises(diagrams.DiagramConflict):
        diagrams.propose(empty, response)
    replacement = diagrams.propose(empty, json.dumps({"base_revision": 4, "root": TREE}))
    assert replacement["pending"]["base_revision"] == 4


def test_generated_tree_cannot_replace_confirmed_nodes_or_supply_ids() -> None:
    """Only the server assigns IDs; an existing tree requires explicit edit operations."""
    with pytest.raises(ValueError):
        diagrams.propose(_initial(), json.dumps({"base_revision": 1, "root": TREE}))
    deep = {"text": "Leaf"}
    for _ in range(diagrams.MAX_DEPTH):
        deep = {"text": "Branch", "children": [deep]}
    for branch in (
        None,
        {"text": "No branches"},
        {"text": "Bad", "children": "not a list"},
        {"text": "Bad", "children": [{"text": "  "}]},
        {"text": "Bad", "children": [{"text": "Injected", "id": "root"}]},
        {"text": "Bad", "children": [{"text": "Extra", "op": "delete"}]},
        {"text": "Wide", "children": [{"text": "Item"}] * diagrams.MAX_NODES},
        deep,
    ):
        with pytest.raises(ValueError):
            diagrams.propose({}, json.dumps({"base_revision": 0, "root": branch}))


def test_subtree_removal_reject_and_replay_protection() -> None:
    """Preview includes every deleted child, and a rejected proposal is never reusable."""
    state = _initial()
    edits = [{"op": "delete", "id": "rain"}]
    staged = diagrams.stage(state, 1, edits)
    key = staged["pending"]["id"]
    assert [change["before"]["id"] for change in staged["pending"]["diff"]] == ["rain", "storm"]
    with pytest.raises(diagrams.DiagramConflict):
        diagrams.stage(staged, 1, edits)
    with pytest.raises(diagrams.DiagramConflict):
        diagrams.undo(staged, 1)
    with pytest.raises(diagrams.DiagramConflict):
        diagrams.decide(staged, 1, "different", confirm=True)
    with pytest.raises(diagrams.DiagramConflict):
        diagrams.decide({**staged, "revision": 2}, 2, key, confirm=True)
    rejected = diagrams.decide(staged, 1, key, confirm=False)
    assert rejected == {**state, "revision": 2}
    with pytest.raises(diagrams.DiagramConflict):
        diagrams.decide(rejected, 2, key, confirm=True)


@pytest.mark.parametrize(
    "operation",
    [
        {"op": "delete", "id": "root"},
        {"op": "rename", "id": "storm", "text": " "},
        {"op": "rename", "id": "root", "text": "\x00"},
        {"op": "rename", "id": "root", "text": "\ud800"},
        {"op": "rename", "id": "root", "text": "x" * 161},
        {"op": "move", "id": "root", "parent": "rain"},
        {"op": "move", "id": "rain", "parent": "storm"},
        {"op": "move", "id": "wind", "parent": []},
        {"op": "rename", "id": "absent", "text": "Ghost"},
        {"op": "add", "id": "rain", "parent": "wind", "text": "Duplicate"},
        {"op": "add", "id": "next", "parent": None, "text": "Second root"},
        {"op": "add", "id": "?", "parent": "root", "text": "Bad ID"},
        {"op": "delete", "id": "wind", "extra": "ignored?"},
        {"op": "replace", "id": "root"},
        {"op": [], "id": "wind"},
    ],
)
def test_invalid_batch_is_atomic(operation: dict) -> None:
    """No valid prefix can leak into a confirmed or pending map after a bad operation."""
    state = _initial()
    before = deepcopy(state)
    with pytest.raises(ValueError):
        diagrams.stage(state, 1, [{"op": "rename", "id": "wind", "text": "Gale"}, operation])
    assert state == before


@pytest.mark.parametrize(
    "response",
    [
        "not json",
        "[]",
        '{"base_revision":0,"base_revision":1,"operations":[]}',
        '{"base_revision":0,"operations":[null]}',
        '{"base_revision":0,"operations":[]}',
        json.dumps({"base_revision": False, "operations": INITIAL}),
        json.dumps({"base_revision": 0, "operations": INITIAL, "confirm": True}),
        json.dumps({"operations": INITIAL}),
    ],
)
def test_malformed_model_response_is_rejected(response: str) -> None:
    """Unexpected response shapes always produce a recoverable ValueError."""
    for state in ({}, {"revision": 0, "nodes": [{"id": "root", "text": "Topic", "parent": None}]}):
        with pytest.raises(ValueError):
            diagrams.propose(state, response)


def test_bounds_and_history() -> None:
    """Map depth, growth, no-op diffs and undo retention are bounded."""
    state = _initial()
    with pytest.raises(ValueError):
        diagrams.stage(state, 1, [{"op": "rename", "id": "root", "text": "Weather"}])
    with pytest.raises(ValueError):
        diagrams.stage(state, 1, INITIAL * 31)
    with pytest.raises(ValueError):
        diagrams.stage(
            state,
            1,
            [
                {"op": "add", "id": f"n{i}", "parent": f"n{i - 1}" if i else "storm", "text": "Level"}
                for i in range(diagrams.MAX_DEPTH)
            ],
        )
    with pytest.raises(ValueError):
        diagrams.stage(
            state,
            1,
            [{"op": "add", "id": f"n{i}", "parent": "root", "text": "Item"} for i in range(diagrams.MAX_NODES)],
        )
    for i in range(diagrams.MAX_HISTORY + 1):
        state = _confirm(diagrams.stage(state, i + 1, [{"op": "rename", "id": "root", "text": str(i)}]))
    assert len(state["history"]) == diagrams.MAX_HISTORY
    assert state["history"][0]["revision"] == 2


@pytest_asyncio.fixture(name="client")
async def _client(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    """Use real owner-filtered SQL on a temporary database without app startup or RLS."""
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        Base.metadata.create_all(connection, tables=[Base.metadata.tables[Thread.__tablename__]])
    async with AsyncSession() as db:
        db.sync_session.bind = engine
        for key, owner, org in (("ours", 1, 10), ("other", 2, 10), ("moved", 1, 12)):
            db.add(Thread(id=key, user_id=owner, organization_id=org, title="Test"))
        await db.commit()
        app = FastAPI()
        app.include_router(routes.router)
        app.dependency_overrides[routes.get_current_user] = lambda: User(id=1, organization_id=10)
        monkeypatch.setattr(routes, "session_scope", lambda _user: nullcontext(db))
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api:
            yield api
    engine.dispose()


@pytest.mark.asyncio
async def test_review_routes_and_export(client: AsyncClient) -> None:
    """Clients confirm by identity only, and stale requests never apply or export a different version."""
    proposal = {"revision": 0, "operations": INITIAL}
    assert (await client.get(PATH)).json()["nodes"] == []
    staged = (await client.post(f"{PATH}/proposals", json=proposal)).json()
    url = f"{PATH}/proposals/{staged['pending']['id']}/confirm"
    assert (await client.post(url, json=proposal)).status_code == 422
    assert (await client.post(url, json={"revision": 1})).status_code == 409
    assert (await client.get(PATH)).json() == staged
    confirmed = (await client.post(url, json={"revision": 0})).json()
    assert confirmed["nodes"] == staged["pending"]["nodes"]
    assert (await client.post(url, json={"revision": 0})).status_code == 409
    assert (await client.get(f"{PATH}/export?revision=0")).status_code == 409
    exported = await client.get(f"{PATH}/export?revision=1")
    assert exported.json() == diagrams.native_spec(_initial(), 1)
    assert "no-store" in exported.headers["cache-control"]
    assert (await client.post(f"{PATH}/proposals", json={**proposal, "revision": 1})).status_code == 422
    restored = (await client.post(f"{PATH}/undo", json={"revision": 1})).json()
    assert restored == {"nodes": [], "history": [], "pending": None, "revision": 2}


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["other", "moved", "missing"])
async def test_routes_hide_foreign_threads(client: AsyncClient, key: str) -> None:
    """Neither a different user nor a changed school can read or update private diagrams."""
    path = f"/threads/{key}/diagram"
    assert (await client.get(path)).status_code == 404
    assert (await client.get(f"{path}/export?revision=0")).status_code == 404
    body = {"revision": 0, "operations": INITIAL}
    assert (await client.post(f"{path}/proposals", json=body)).status_code == 404
    for action in ("proposals/id/confirm", "proposals/id/reject", "undo"):
        assert (await client.post(f"{path}/{action}", json={"revision": 0})).status_code == 404
