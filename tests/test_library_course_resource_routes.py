"""Course publication lifecycle with synthetic multipart requests and isolated storage."""

import asyncio
import io
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.library_course_resources import LibraryCourseResource
from routers.api import library_course_resources as routes
from services.library import course_resource_storage as storage
from utils.auth import get_current_user

_URL = "/api/my-library/course-resources"
_HTML = b"<!doctype html><html>Lesson</html>"
_FILES = {"file": ("lesson.html", _HTML, "text/html")}
_PREFIX = "42/workspace/lesson"


@pytest.fixture(name="world")
def fixture_world(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Use the real multipart parser and mock only the route's external dependencies."""
    world = MagicMock()
    world.user = Mock(spec=User, id=42, organization_id=7, role="teacher")
    world.request = MagicMock(spec=Request)
    world.request.is_disconnected.return_value = False
    db = MagicMock(spec=AsyncSession)
    db.__aenter__.return_value = db
    db.scalar.return_value = 0
    world.db = db
    monkeypatch.setattr(routes, "user_rls_session", Mock(return_value=db))
    monkeypatch.setattr(routes, "generate_course_resource_uuid", lambda: "lesson")
    for name in ("store_course_site", "replace_course_site", "delete_course_site", "check_endpoint_rate_limit"):
        dependency = AsyncMock()
        setattr(world, name, dependency)
        monkeypatch.setattr(routes, name, dependency)
    monkeypatch.setattr(routes, "course_viewer_counts", AsyncMock(return_value={}))
    api = FastAPI()
    api.include_router(routes.router, prefix="/api")
    api.dependency_overrides[get_current_user] = lambda: world.user
    world.client = TestClient(api)
    return world


@pytest.mark.parametrize("workspace", [True, False])
def test_workspace_and_legacy_forms(world: MagicMock, workspace: bool) -> None:
    """Only the workspace form flag selects the workspace backend."""
    data = {"title": "  课堂  "}
    if workspace:
        data["workspace"] = "true"
    result = world.client.post(_URL, files=_FILES, data=data)
    assert result.status_code == 200
    assert result.json()["title"] == "课堂"
    assert result.json()["byte_size"] == len(_HTML)
    prefix = _PREFIX if workspace else "42/lesson"
    world.store_course_site.assert_awaited_once_with(prefix, {"index.html": _HTML})
    row = world.db.add.call_args.args[0]
    assert row.cos_prefix == prefix
    assert row.user_id == 42 and row.organization_id == 7
    world.db.commit.assert_awaited_once()
    world.delete_course_site.assert_not_awaited()


@pytest.mark.asyncio
async def test_local_workspace_publication(world: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise multipart publication and replacement against the same local site and share link."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(storage, "local_root", lambda: tmp_path)
    monkeypatch.setattr(storage, "cos_credentials_configured", Mock(side_effect=AssertionError("Unexpected COS")))
    for name in ("store_course_site", "replace_course_site", "delete_course_site"):
        monkeypatch.setattr(routes, name, getattr(storage, name))

    result = world.client.post(_URL, files=_FILES, data={"workspace": "true", "title": "课堂"})
    assert result.status_code == 200
    published = result.json()
    row = world.db.add.call_args.args[0]
    assert row.cos_prefix == _PREFIX
    assert await storage.read_course_file(row.cos_prefix, row.entry_path) == _HTML
    world.db.scalar.return_value = row
    replacement = "<!doctype html><html><body>新课堂</body></html>".encode()
    files = {"file": ("updated.html", replacement, "text/html")}
    result = world.client.post(f"{_URL}/{published['id']}/replace", files=files)
    assert result.status_code == 200
    assert result.json()["share_path"] == published["share_path"]
    assert result.json()["byte_size"] == len(replacement)
    assert await storage.read_course_file(row.cos_prefix, row.entry_path) == replacement
    assert world.client.delete(f"{_URL}/{published['id']}").json() == {"ok": True}
    world.db.delete.assert_awaited_once_with(row)
    assert await storage.read_course_file(row.cos_prefix, row.entry_path) is None
    assert not (tmp_path / _PREFIX).exists()


def test_student_restriction_is_workspace_only(world: MagicMock) -> None:
    """The workspace publication flag enforces the same eligibility as the editor."""
    world.user.role = "student"
    assert world.client.post(_URL, files=_FILES, data={"workspace": "true"}).status_code == 403
    world.store_course_site.assert_not_awaited()
    assert world.client.post(_URL, files=_FILES).status_code == 200


@pytest.mark.asyncio
async def test_upload_closed_before_storage(world: MagicMock) -> None:
    """A multipart spool is released before a potentially slow COS upload."""
    upload = UploadFile(io.BytesIO(_HTML), filename="lesson.html")

    async def store(prefix: str, files: dict[str, bytes]) -> None:
        assert prefix == _PREFIX and files["index.html"] == _HTML
        assert upload.file.closed
        db = world.db
        db.__aexit__.assert_awaited_once()

    world.store_course_site.side_effect = store
    await routes.save_library_course_resource(world.request, world.user, upload, workspace=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["size", "cancel", "empty", "rate"])
async def test_failed_upload_closed(world: MagicMock, reason: str) -> None:
    """Quota rejection, cancelled reads and empty uploads close their spool."""
    upload = UploadFile(io.BytesIO(), filename="lesson.html")
    if reason == "size":
        upload.size = routes.MAX_COURSE_ZIP_BYTES + 1
    elif reason == "cancel":
        upload.read = AsyncMock(side_effect=asyncio.CancelledError)
    elif reason == "rate":
        world.check_endpoint_rate_limit.side_effect = HTTPException(429)
    with pytest.raises(asyncio.CancelledError if reason == "cancel" else HTTPException) as caught:
        await routes.replace_library_course_resource("lesson", world.request, world.user, upload)
    if isinstance(caught.value, HTTPException):
        assert caught.value.status_code == {"size": 413, "empty": 400, "rate": 429}[reason]
    assert upload.file.closed
    world.replace_course_site.assert_not_awaited()


def test_invalid_archives_rejected_before_storage(world: MagicMock) -> None:
    """Reject duplicate normalized member names and malformed deflate streams as bad input."""
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as pack:
        pack.writestr("index.html", _HTML)
    corrupted = bytearray(archive.getvalue())
    corrupted[30 + len("index.html")] = 0xFF
    with zipfile.ZipFile(archive, "a") as pack:
        pack.writestr("./index.html", _HTML)
    for payload in (bytes(corrupted), archive.getvalue()):
        result = world.client.post(_URL, files={"file": ("lesson.zip", payload)})
        assert result.status_code == 400
    world.store_course_site.assert_not_awaited()


def test_capacity_checked_before_and_after_store(world: MagicMock) -> None:
    """A late competing insert must not leave this request's files behind."""
    world.db.scalar.side_effect = [routes.MAX_COURSE_RESOURCES_PER_USER]
    assert world.client.post(_URL, files=_FILES).status_code == 400
    world.store_course_site.assert_not_awaited()
    world.db.scalar.side_effect = [0, None, routes.MAX_COURSE_RESOURCES_PER_USER]
    assert world.client.post(_URL, files=_FILES, data={"workspace": "true"}).status_code == 400
    world.delete_course_site.assert_awaited_once_with(_PREFIX)
    world.db.commit.assert_not_awaited()


def test_partial_store_has_one_cleanup_owner(world: MagicMock) -> None:
    """The storage layer already cleans partial writes, even on cancellation."""
    world.store_course_site.side_effect = RuntimeError("COS unavailable")
    assert world.client.post(_URL, files=_FILES).status_code == 500
    world.delete_course_site.assert_not_awaited()
    world.db.commit.assert_not_awaited()


@pytest.mark.parametrize("retry_success", [True, False])
def test_commit_retry_and_cleanup(world: MagicMock, retry_success: bool) -> None:
    """A failed retry cleans the staged site; a successful retry keeps it."""
    collision = IntegrityError("insert", None, ValueError("share token"))
    world.db.commit.side_effect = [collision, None if retry_success else SQLAlchemyError("failed")]
    result = world.client.post(_URL, files=_FILES, data={"workspace": "true"})
    world.db.rollback.assert_awaited_once()
    assert world.db.commit.await_count == 2
    if retry_success:
        assert result.status_code == 200
        world.delete_course_site.assert_not_awaited()
    else:
        assert result.status_code == 500
        world.delete_course_site.assert_awaited_once_with(_PREFIX)


@pytest.mark.asyncio
async def test_disconnect_discards_staged_upload(world: MagicMock) -> None:
    """A disconnected browser no longer wants a new library item."""
    world.request.is_disconnected.return_value = True
    upload = UploadFile(io.BytesIO(_HTML), filename="lesson.html")
    with pytest.raises(HTTPException) as caught:
        await routes.save_library_course_resource(world.request, world.user, upload, workspace=True)
    assert caught.value.status_code == 499
    world.delete_course_site.assert_awaited_once_with(_PREFIX)
    world.db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_cancel_during_commit_keeps_published_site(world: MagicMock) -> None:
    """Wait for the real commit result before deciding which files to remove."""
    started = asyncio.Event()
    release = asyncio.Event()
    committed = asyncio.Event()

    async def commit() -> None:
        started.set()
        await release.wait()
        committed.set()

    world.db.commit.side_effect = commit
    upload = UploadFile(io.BytesIO(_HTML), filename="lesson.html")
    saving = asyncio.create_task(routes.save_library_course_resource(world.request, world.user, upload, workspace=True))
    await asyncio.wait_for(started.wait(), timeout=5)
    saving.cancel()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await saving
    assert committed.is_set()
    world.delete_course_site.assert_not_awaited()


@pytest.mark.parametrize("replace", [True, False])
def test_site_change_failure_rolls_back(world: MagicMock, replace: bool) -> None:
    """A storage failure aborts the transaction and preserves a retryable row."""
    world.db.scalar.return_value = LibraryCourseResource(id="lesson", cos_prefix=_PREFIX)
    if replace:
        world.replace_course_site.side_effect = RuntimeError("COS replacement failed")
        result = world.client.post(f"{_URL}/lesson/replace", files=_FILES)
        world.replace_course_site.assert_awaited_once_with(_PREFIX, {"index.html": _HTML})
    else:
        world.delete_course_site.side_effect = RuntimeError("COS delete failed")
        result = world.client.delete(f"{_URL}/lesson")
        world.delete_course_site.assert_awaited_once_with(_PREFIX)
    assert result.status_code == 500
    db = world.db
    db.flush.assert_awaited_once()
    begin = db.begin.return_value
    assert begin.__aexit__.await_args.args[0] is RuntimeError
