"""Registered workspace API, real private temp files, and isolated COS/DB doubles."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from config.database import get_async_db
from routers.api import router
from services.features import teaching_workspace as storage
from services.utils import tencent_cos_client as cos
from utils.auth import get_current_user

_TASKS = "/api/teaching-workspace/tasks"
_SKILLS = "/api/teaching-workspace/skills"
_ID = "ba5db116-8534-4890-b980-0d8835b35e27"
_TASK = f"{_TASKS}/{_ID}"
_SKILL = f"{_SKILLS}/{_ID}"
_STATE = {
    "source": {"nodes": [{"label": "课堂\n笔记"}]},
    "revisions": [{"prompt": "蓝色", "plan": {"slides": [1, 2]}}],
    "resources": ["水的沸点"],
    "styles": [None, True, 0.75],
}
_CREATE = {"title": "水的沸点", "version": 0, "state": _STATE}
_BUNDLE = {"name": "蓝色", "skill": {"markdown": "# Blue\n<script>data</script>", "style": {"color": "#034"}}}
_EMPTY = {"items": [], "total": 0}


@pytest.fixture(name="db")
def fixture_db() -> AsyncMock:
    """Record advisory locks without requiring a database connection."""
    return AsyncMock()


@pytest.fixture(name="api")
def fixture_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db: AsyncMock) -> FastAPI:
    """Keep all data local by default, even on a machine with configured COS."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("COS_ENV_PREFIX", raising=False)
    monkeypatch.setattr(storage, "LOCAL_ROOT", tmp_path / "private")
    monkeypatch.setattr(cos, "cos_credentials_configured", lambda: True)
    monkeypatch.setattr(cos, "get_cos_client", Mock(side_effect=AssertionError("Unexpected COS access")))
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_async_db] = lambda: db
    return app


@pytest.fixture(name="client")
def fixture_client(api: FastAPI) -> TestClient:
    """Authenticate as a regular account without teacher or admin privileges."""
    api.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=42)
    return TestClient(api)


def test_requires_auth(api: FastAPI) -> None:
    """All methods must authenticate before touching a record."""
    anonymous = TestClient(api)
    for url in (_TASKS, _TASK, _SKILLS, _SKILL):
        assert anonymous.get(url).status_code == 401
    for url, body in ((_TASK, _CREATE), (_SKILL, _BUNDLE)):
        assert anonymous.put(url, json=body).status_code == 401
        assert anonymous.delete(url).status_code == 401
    assert not storage.LOCAL_ROOT.exists()


@pytest.mark.parametrize("environment", ["dev", "development"])
def test_history_and_revision(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, environment: str, db: AsyncMock
) -> None:
    """Persist opaque state, order by last save, and never resurrect a stale version."""
    monkeypatch.setenv("ENVIRONMENT", environment)
    assert client.get(_TASKS).json() == _EMPTY
    assert client.get(_TASK).status_code == 404
    created = client.put(_TASK, json=_CREATE)
    assert created.status_code == 200
    first = created.json()
    assert first == {"id": _ID, "title": _CREATE["title"], "updated_at": first["updated_at"], "version": 1}
    assert datetime.fromisoformat(first["updated_at"]).tzinfo is not None
    assert client.get(_TASK).json() == {**first, "state": _STATE}
    assert client.put(_TASK, json=_CREATE).json() == first
    assert client.put(_TASK, json={**_CREATE, "title": "different"}).status_code == 409
    assert client.put(_TASK, json={**_CREATE, "state": {}}).status_code == 409
    other = client.put(f"{_TASKS}/{uuid4()}", json=_CREATE).json()
    assert client.get(_TASKS).json() == {"items": [other, first], "total": 2}
    revised = {**_CREATE, "version": 1, "title": "课\n堂" * 66, "state": {"history": [_STATE]}}
    latest = client.put(_TASK, json=revised).json()
    assert latest["version"] == 2
    assert client.put(_TASK, json=revised).json() == latest
    assert client.put(_TASK, json={**revised, "version": 0}).status_code == 409
    history = client.get(_TASKS)
    assert history.json() == {"items": [latest, other], "total": 2}
    assert history.headers["cache-control"] == "private, no-store"
    assert client.get(_TASK).json() == {**latest, "state": revised["state"]}
    path = storage.LOCAL_ROOT / "42" / "tasks" / f"{_ID}.jsonl"
    assert path.stat().st_mode & 0o777 == 0o600
    assert client.delete(_TASK).status_code == 422
    assert client.delete(f"{_TASK}?version=1").status_code == 409
    assert client.get(_TASK).json()["version"] == 2
    assert client.delete(f"{_TASK}?version=2").status_code == 204
    assert not path.exists()
    assert client.get(_TASKS).json() == {"items": [other], "total": 1}
    assert client.get(_TASK).status_code == 404
    assert client.put(_TASK, json={**revised, "version": 2}).status_code == 409
    db.scalar.assert_not_awaited()


def test_retry_json_identity(client: TestClient) -> None:
    """A reordered object is a retry, but type changes are not."""
    first = client.put(_TASK, json={**_CREATE, "state": {"x": 1, "flag": True}}).json()
    assert client.put(_TASK, json={**_CREATE, "state": {"flag": True, "x": 1}}).json() == first
    assert client.put(_TASK, json={**_CREATE, "state": {"x": 1, "flag": 1}}).status_code == 409


def test_transcript_save_and_copy(client: TestClient) -> None:
    """Persist generation boundaries and fork the client's compact snapshot independently."""
    bundle = {"name": "蓝色", "skill": {"name": "蓝色", "guidance": "使用深蓝色", "styles": []}}
    assert client.put(_SKILL, json=bundle).json() == {"id": _ID, **bundle}
    installed = client.get(_SKILL).json()
    selection = {"theme": "orbit", "files": [], "skills": [{"id": installed["id"], "preset": 0}]}
    user = {"role": "user", "text": "解释沸点\n举例", "parent": -1}
    pending = {
        "source": None,
        "topic": "水的沸点",
        "prompt": user["text"],
        "selection": selection,
        "packages": [installed],
        "resources": [],
        "revisions": [],
        "active": -1,
        "pendingGeneration": str(uuid4()),
        "messages": [user, {"role": "assistant", "tools": [], "status": "building"}],
    }
    create = {**_CREATE, "state": pending}
    first = client.put(_TASK, json=create).json()
    assert first["version"] == 1
    assert client.get(_TASK).json() == {**first, "state": pending}
    assert client.put(_TASK, json=create).json() == first
    competing = {**pending, "pendingGeneration": str(uuid4())}
    assert client.put(_TASK, json={**create, "state": competing}).status_code == 409

    html = "<!doctype html><html><body>水的沸点\n🌡️</body></html>"
    revision = {"request": user["text"], "html": html, "parent": -1, "selection": selection}
    ready = {"role": "assistant", "tools": ["read_prompt", "read_skill"], "status": "ready", "revision": 0}
    completed = {**pending, "prompt": "", "revisions": [revision], "active": 0, "messages": [user, ready]}
    del completed["pendingGeneration"]
    failed = [
        {"role": "user", "text": "再加一个案例", "parent": 0},
        {"role": "assistant", "tools": ["read_prompt"], "status": "failed"},
    ]
    history = {**completed, "messages": [user, ready, *failed]}
    updated = client.put(_TASK, json={**create, "version": 1, "state": history}).json()
    assert updated["version"] == 2
    assert client.delete(_SKILL).status_code == 204
    assert client.get(_SKILLS).json() == _EMPTY
    assert client.get(_SKILL).status_code == 404
    assert client.get(_TASK).json() == {**updated, "state": history}

    copy_url = f"{_TASKS}/{uuid4()}"
    copied = client.put(copy_url, json={**create, "state": completed}).json()
    assert copied["version"] == 1
    assert client.get(_TASKS).json() == {"items": [copied, updated], "total": 2}
    assert client.delete(f"{_TASK}?version=2").status_code == 204
    assert client.get(copy_url).json() == {**copied, "state": completed}
    assert client.delete(f"{copy_url}?version=1").status_code == 204
    assert client.get(_TASKS).json() == _EMPTY


@pytest.mark.parametrize("field", ["slug", "version"])
def test_empty_skill_identity_does_not_break_picker(client: TestClient, field: str) -> None:
    """A legacy empty identity invalidates the picker's entire page, including from cache."""
    catalog = {"slug": "blue", "version": "1", "publisher": "", field: ""}
    bundle = {**_BUNDLE, "skill": {"catalog": catalog}}
    assert client.put(_SKILL, json=bundle).status_code == 200
    summary = {"id": _ID, "name": bundle["name"], "catalog": None}
    assert client.get(_SKILLS).json() == {"items": [summary], "total": 1}
    index = storage.LOCAL_ROOT / "42" / "skills" / "index-v1.json"
    index.write_text(json.dumps([{**summary, "catalog": catalog}]), encoding="utf-8")
    assert client.get(_SKILLS).json() == {"items": [summary], "total": 1}
    assert client.get(_SKILL).json() == {"id": _ID, **bundle}


def test_search_and_pagination(client: TestClient) -> None:
    """Filter before slicing; total is independent of the requested window."""
    items = [
        client.put(f"{_TASKS}/{uuid4()}", json={**_CREATE, "title": title}).json()
        for title in ("Straße", "STRASSE 2", "水的沸点", "Hauptstraße")
    ]
    assert client.get(f"{_TASKS}?limit=1&offset=1&q=Strasse").json() == {"items": [items[1]], "total": 3}
    assert client.get(f"{_TASKS}?offset=3&q=straße").json() == {"items": [], "total": 3}
    assert client.get(f"{_TASKS}?q=沸").json() == {"items": [items[2]], "total": 1}
    catalog = {"slug": "blue", "version": "1.0.0", "publisher": "Teacher"}
    bundle = {"name": "Blue", "skill": {**_BUNDLE["skill"], "catalog": {**catalog, "notes": "private"}}}
    assert client.put(_SKILL, json=bundle).status_code == 200
    for name in ("Light Blue", "Green"):
        assert client.put(f"{_SKILLS}/{uuid4()}", json={**_BUNDLE, "name": name}).status_code == 200
    summary = {"id": _ID, "name": "Blue", "catalog": catalog}
    assert client.get(f"{_SKILLS}?limit=1&offset=0&q=blu").json() == {"items": [summary], "total": 2}
    assert client.get(_SKILL).json() == {"id": _ID, **bundle}
    for collection in (_SKILLS, _TASKS):
        for params in ("limit=0", "limit=101", "offset=-1"):
            assert client.get(f"{collection}?{params}").status_code == 422
        index = storage.LOCAL_ROOT / "42" / collection.rsplit("/", 1)[1] / "index-v1.json"
        assert index.stat().st_mode & 0o777 == 0o600
        assert not any(key in index.read_bytes() for key in (b'"state"', b'"skill"', b"markdown", b"private"))


def test_owner_isolation_and_immutable_skills(client: TestClient, api: FastAPI) -> None:
    """Identical client IDs in different accounts are independent for every operation."""
    installed = {"id": _ID, **_BUNDLE}
    assert client.put(_SKILL, json=_BUNDLE).json() == installed
    assert client.put(_SKILL, json=_BUNDLE).json() == installed
    assert client.put(_SKILL, json={**_BUNDLE, "skill": {}}).status_code == 409
    assert client.put(_TASK, json=_CREATE).status_code == 200
    api.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=420)
    assert client.get(_TASKS).json() == client.get(_SKILLS).json() == _EMPTY
    assert client.get(_TASK).status_code == 404
    assert client.get(_SKILL).status_code == 404
    assert client.put(_TASK, json={**_CREATE, "version": 1}).status_code == 409
    assert client.put(_TASK, json={**_CREATE, "state": {}}).status_code == 200
    assert client.put(_SKILL, json={**_BUNDLE, "skill": {}}).status_code == 200
    assert client.delete(f"{_TASK}?version=1").status_code == client.delete(_SKILL).status_code == 204
    assert client.get(_TASKS).json() == client.get(_SKILLS).json() == _EMPTY
    api.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=42)
    assert client.get(_TASK).json()["state"] == _STATE
    assert client.get(_SKILL).json() == installed
    summary = {"id": _ID, "name": _BUNDLE["name"], "catalog": None}
    assert client.get(_SKILLS).json() == {"items": [summary], "total": 1}


def test_concurrent_compare_and_swap(client: TestClient) -> None:
    """Only one of two simultaneous editors may publish version two."""
    assert client.put(_TASK, json=_CREATE).status_code == 200

    def revise(title: str) -> int:
        return client.put(_TASK, json={**_CREATE, "version": 1, "title": title}).status_code

    with ThreadPoolExecutor(max_workers=2) as writers:
        statuses = list(writers.map(revise, ("first", "second")))
    assert sorted(statuses) == [200, 409]
    final = client.get(_TASK).json()
    assert final["version"] == 2
    assert final["title"] == ("first", "second")[statuses.index(200)]


def test_concurrent_distinct_saves_and_delete(client: TestClient) -> None:
    """Separate requests must not lose updates to different rows of the same index."""
    ids = [str(uuid4()) for _ in range(8)]

    def create(item_id: str) -> int:
        return client.put(f"{_TASKS}/{item_id}", json=_CREATE).status_code

    with ThreadPoolExecutor(max_workers=4) as writers:
        assert list(writers.map(create, ids)) == [200] * len(ids)
        url = f"{_TASKS}/{ids[0]}"
        edited = writers.submit(client.put, url, json={**_CREATE, "version": 1})
        deleted = writers.submit(client.delete, f"{url}?version=1")
        statuses = (edited.result().status_code, deleted.result().status_code)
    assert statuses in ((200, 409), (409, 204))
    versions = {item["id"]: item["version"] for item in client.get(_TASKS).json()["items"]}
    expected = dict.fromkeys(ids[1:], 1)
    if statuses[0] == 200:
        expected[ids[0]] = 2
    assert versions == expected


@pytest.mark.parametrize("item_id", ["not-a-uuid", _ID.upper(), _ID.replace("-4890", "-1890"), _ID.replace("-", "")])
def test_reject_noncanonical_ids(client: TestClient, item_id: str) -> None:
    """Reject non-v4 and noncanonical forms on all paths."""
    for url, body in ((_TASKS, _CREATE), (_SKILLS, _BUNDLE)):
        assert client.put(f"{url}/{item_id}", json=body).status_code == 422
        assert client.delete(f"{url}/{item_id}").status_code == 422
    assert client.get(f"{_TASKS}/{item_id}").status_code == 422
    assert not storage.LOCAL_ROOT.exists()


def test_input_bounds(client: TestClient) -> None:
    """Reject control fields, non-object data, and records over the UTF-8 byte limits."""
    for change in ({"title": "课" * 201}, {"version": True}, {"version": -1}, {"state": []}, {"user_id": 42}):
        assert client.put(_TASK, json={**_CREATE, **change}).status_code == 422
    for change in ({"skill": "not an object"}, {"owner_id": 42}):
        assert client.put(_SKILL, json={**_BUNDLE, **change}).status_code == 422
    assert client.put(_SKILL, json={**_BUNDLE, "skill": {"text": "字" * 180_000}}).status_code == 413
    assert client.put(_TASK, json={**_CREATE, "state": {"text": "字" * 1_800_000}}).status_code == 413
    assert not storage.LOCAL_ROOT.exists()


@pytest.mark.parametrize("environment", ["test", "staging", "prod", "production", ""])
def test_missing_cos_fails_closed(client: TestClient, monkeypatch: pytest.MonkeyPatch, environment: str) -> None:
    """No non-development environment may silently create a local copy."""
    monkeypatch.setenv("ENVIRONMENT", environment)
    monkeypatch.setattr(cos, "cos_credentials_configured", lambda: False)
    assert client.get(_TASKS).status_code == 503
    assert client.get(_TASK).status_code == 503
    for url, body in ((_TASK, _CREATE), (_SKILL, _BUNDLE)):
        assert client.put(url, json=body).status_code == 503
        assert client.delete(f"{url}?version=1").status_code == 503
    assert not storage.LOCAL_ROOT.exists()


@pytest.fixture(name="remote")
def fixture_remote(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Store private object bodies across requests, with the real COS upload and delete helpers."""
    monkeypatch.setenv("ENVIRONMENT", "test")
    remote = Mock()
    objects: dict[str, bytes] = {}
    remote.objects = objects

    def read(key: str, *, max_bytes: int | None, **_kwargs: object) -> bytes | None:
        return objects[key][:max_bytes] if key in objects else None

    remote.read = Mock(side_effect=read)
    remote.put_object.side_effect = lambda **kwargs: objects.update({kwargs["Key"]: kwargs["Body"]})
    remote.delete_object.side_effect = lambda **kwargs: objects.pop(kwargs["Key"], None)
    remote.list_objects.side_effect = lambda **kwargs: {
        "Contents": [{"Key": key} for key in objects if key.startswith(kwargs["Prefix"])],
        "IsTruncated": "false",
    }
    monkeypatch.setattr(cos, "get_cos_client", lambda: remote)
    monkeypatch.setattr(cos, "get_object_bytes", remote.read)
    return remote


@pytest.mark.parametrize(("environment", "prefix"), [("test", "test"), ("staging", "staging"), ("prod", "production")])
def test_private_cos(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, db: AsyncMock, remote: Mock, environment: str, prefix: str
) -> None:
    """All workers use one private index and the same advisory lock for lists and updates."""
    monkeypatch.setenv("ENVIRONMENT", environment)
    folder = f"{prefix}/teaching-workspace/42/tasks/"
    key = f"{folder}{_ID}.jsonl"
    saved = client.put(_TASK, json=_CREATE).json()
    db.scalar.assert_awaited_once()
    assert "pg_advisory_xact_lock" in str(db.scalar.await_args.args[0])
    assert key in remote.objects
    assert client.get(_TASK).json() == {**saved, "state": _STATE}
    assert client.put(_TASK, json=_CREATE).json() == saved
    assert remote.put_object.call_count == 2
    other = client.put(f"{_TASKS}/{uuid4()}", json=_CREATE).json()
    remote.read.reset_mock()
    assert client.get(_TASKS).json() == {"items": [other, saved], "total": 2}
    remote.read.assert_called_once_with(f"{folder}index-v1.json", max_bytes=None, max_retries=1, raise_on_error=True)
    assert client.delete(f"{_TASK}?version=1").status_code == 204
    assert key not in remote.objects
    assert client.get(_TASKS).json() == {"items": [other], "total": 1}
    assert db.scalar.await_count == 6
    for lock in db.scalar.await_args_list:
        assert folder.rstrip("/") in lock.args[0].compile().params.values()
    assert client.put(_SKILL, json=_BUNDLE).status_code == 200
    assert f"{prefix}/teaching-workspace/42/skills/{_ID}.jsonl" in remote.objects
    assert all(call.kwargs["ACL"] == "private" for call in remote.put_object.call_args_list)
    assert not storage.LOCAL_ROOT.exists()


def test_cos_legacy_backfill(client: TestClient, remote: Mock) -> None:
    """One paged legacy scan, then one metadata GET per list regardless of collection size."""
    folder = "test/teaching-workspace/42/tasks/"
    key = f"{folder}{_ID}.jsonl"
    saved = {"id": _ID, "title": "Old", "version": 3, "updated_at": "2026-01-01T00:00:00+00:00"}
    remote.objects[key] = json.dumps(saved).encode() + b"\n" + json.dumps(_STATE).encode()
    remote.list_objects.side_effect = [
        {"Contents": [{"Key": key.replace("/42/", "/420/")}], "IsTruncated": "true", "NextMarker": "next"},
        {"Contents": [{"Key": key}], "IsTruncated": "false"},
    ]
    assert client.get(_TASKS).json() == {"items": [saved], "total": 1}
    remote.list_objects.assert_called_with(Bucket=cos.COS_BUCKET, Prefix=folder, Marker="next")
    remote.read.assert_called_with(key, max_bytes=2048, max_retries=1, raise_on_error=True)
    assert remote.read.call_count == 2
    assert client.get(f"{_TASKS}?q=OLD").json() == {"items": [saved], "total": 1}
    assert remote.read.call_count == 3
    skill_folder = "test/teaching-workspace/42/skills/"
    keys = [f"{skill_folder}{uuid4()}.jsonl" for _ in range(35)]
    for skill in keys:
        item = {"id": Path(skill).stem, "name": "Style", "skill": {"catalog": "legacy", "text": "private"}}
        remote.objects[skill] = json.dumps(item).encode()
    remote.list_objects.side_effect = [{"Contents": [{"Key": k} for k in keys], "IsTruncated": "false"}]
    first = client.get(_SKILLS).json()
    assert first["total"] == 35
    assert len(first["items"]) == 30
    assert all(item["catalog"] is None and "skill" not in item for item in first["items"])
    remote.read.reset_mock()
    assert len(client.get(f"{_SKILLS}?offset=30").json()["items"]) == 5
    remote.read.assert_called_once_with(
        f"{skill_folder}index-v1.json", max_bytes=None, max_retries=1, raise_on_error=True
    )


def test_cos_cache_failures(client: TestClient, remote: Mock) -> None:
    """An invalidation failure must abort; a lost cache publication must self-heal."""
    first = client.put(_TASK, json=_CREATE).json()
    updated = {**_CREATE, "version": 1, "title": "Revised"}
    remote.delete_object.side_effect = OSError("failed invalidation")
    assert client.put(_TASK, json=updated).status_code == 503
    assert client.get(_TASK).json()["version"] == 1
    assert client.get(_TASKS).json() == {"items": [first], "total": 1}
    remote.delete_object.side_effect = lambda **kwargs: remote.objects.pop(kwargs["Key"], None)
    upload = remote.put_object.side_effect

    def lose_index(**kwargs: object) -> None:
        if str(kwargs["Key"]).endswith(".json"):
            raise OSError("lost index")
        upload(**kwargs)

    remote.put_object.side_effect = lose_index
    second = client.put(_TASK, json=updated).json()
    assert second["version"] == 2
    assert not any(key.endswith(".json") for key in remote.objects)
    remote.put_object.side_effect = upload
    assert client.get(_TASKS).json() == {"items": [second], "total": 1}
    assert any(key.endswith(".json") for key in remote.objects)


def test_cos_outage_is_not_empty_history(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed read cannot permit a blind overwrite, even for version zero."""
    monkeypatch.setenv("ENVIRONMENT", "test")
    remote = Mock()
    monkeypatch.setattr(cos, "get_cos_client", lambda: remote)
    remote.list_objects.side_effect = OSError("down")
    remote.get_object.side_effect = OSError("down")
    remote.delete_object.side_effect = OSError("down")
    assert client.get(_SKILLS).status_code == 503
    assert client.put(_TASK, json=_CREATE).status_code == 503
    remote.put_object.assert_not_called()
    assert client.delete(f"{_TASK}?version=1").status_code == 503

    def unreadable(*_args: object, raise_on_error: bool = False, **_kwargs: object) -> None:
        if raise_on_error:
            raise OSError("down")

    monkeypatch.setattr(cos, "get_object_bytes", unreadable)
    assert client.get(_TASKS).status_code == 503
    remote.list_objects.side_effect = None
    remote.list_objects.return_value = {"IsTruncated": "false"}
    remote.put_object.side_effect = OSError("down")
    assert client.put(_TASK, json=_CREATE).status_code == 503
    assert not storage.LOCAL_ROOT.exists()


def test_local_interrupted_write(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove abandoned staging files under lock, and never expose an incomplete revision."""
    first = client.put(_TASK, json=_CREATE).json()
    folder = storage.LOCAL_ROOT / "42" / "tasks"
    pending = folder / ".workspace-pending"
    pending.write_bytes(b"abandoned")
    unrelated = folder / "other.tmp"
    unrelated.write_bytes(b"unrelated")
    assert client.get(_TASKS).json() == {"items": [first], "total": 1}
    assert not pending.exists()
    with monkeypatch.context() as scoped:
        scoped.setattr(storage.os, "replace", Mock(side_effect=OSError("disk full")))
        assert client.put(_TASK, json={**_CREATE, "version": 1, "title": "failed"}).status_code == 503
    assert not pending.exists()
    assert unrelated.read_bytes() == b"unrelated"
    assert client.get(_TASK).json() == {**first, "state": _STATE}
    assert client.get(_TASKS).json() == {"items": [first], "total": 1}


def test_malformed_records_do_not_block_other_tasks(client: TestClient, remote: Mock) -> None:
    """Cold rebuild skips unusable entries but keeps the authoritative objects intact."""
    folder = "test/teaching-workspace/42/tasks/"
    broken = f"{folder}{_ID}.jsonl"
    remote.objects[broken] = b"{truncated"
    saved = client.put(f"{_TASKS}/{uuid4()}", json=_CREATE).json()
    assert saved["version"] == 1
    assert client.get(_TASKS).json() == {"items": [saved], "total": 1}
    assert client.get(_TASK).status_code == 503
    assert client.put(_TASK, json=_CREATE).status_code == 503
    assert remote.objects[broken] == b"{truncated"
    remote.objects[broken] = remote.objects[f"{folder}{saved['id']}.jsonl"]
    assert client.get(_TASK).status_code == 503
    assert client.delete(f"{_TASK}?version=1").status_code == 503


def test_cos_incomplete_inventory(client: TestClient, remote: Mock) -> None:
    """A looping or malformed page marker must not publish an incomplete index."""
    remote.list_objects.side_effect = [
        {"IsTruncated": True, "NextMarker": "a"},
        {"IsTruncated": True, "NextMarker": "b"},
        {"IsTruncated": True, "NextMarker": "a"},
    ]
    assert client.get(_TASKS).status_code == 503
    remote.put_object.assert_not_called()
    remote.list_objects.side_effect = [{"IsTruncated": "true"}]
    assert client.put(_TASK, json=_CREATE).status_code == 503
    remote.put_object.assert_not_called()


def test_last_record_cleanup(client: TestClient, remote: Mock) -> None:
    """Empty collections do not leave private index objects or placeholders."""
    assert client.get(_TASKS).json() == _EMPTY
    assert client.put(_TASK, json=_CREATE).status_code == 200
    assert client.delete(f"{_TASK}?version=1").status_code == 204
    assert client.put(_SKILL, json={**_BUNDLE, "skill": {"flag": False}}).status_code == 200
    assert client.put(_SKILL, json={**_BUNDLE, "skill": {"flag": 0}}).status_code == 409
    assert client.delete(_SKILL).status_code == 204
    assert client.get(_SKILLS).json() == _EMPTY
    assert not remote.objects
