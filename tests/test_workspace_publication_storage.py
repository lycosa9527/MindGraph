"""Offline failure paths for workspace publication and the underlying COS transport."""

import asyncio
from io import BytesIO
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from starlette.requests import Request
from urllib3.exceptions import ProtocolError

from services.library import course_resource_serve as serve
from services.library import course_resource_storage as storage
from services.library.course_resource_handoff import COURSE_COOKIE_NAME
from services.utils import tencent_cos_client as cos

_PREFIX = storage.logical_prefix_for(42, "demo", workspace=True)
_FILES = {"index.html": b"lesson", "assets/file.js": b"code"}


@pytest.fixture(name="remote")
def fixture_remote(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Use the actual COS client helpers, with a memory-only transport."""
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setattr(storage, "cos_credentials_configured", lambda: True)
    monkeypatch.setattr(storage, "local_root", Mock(side_effect=AssertionError("local storage used")))
    client = Mock()
    monkeypatch.setattr(cos, "get_cos_client", lambda: client)
    objects: dict[str, bytes] = {}
    client.objects = objects
    client.base = storage.full_course_cos_key(_PREFIX) + "/"
    client.put_object.side_effect = lambda **params: objects.update({params["Key"]: params["Body"]})
    client.delete_object.side_effect = lambda **params: objects.pop(params["Key"], None)
    client.list_objects.side_effect = lambda **kwargs: {
        "Contents": [{"Key": key} for key in objects if key.startswith(kwargs["Prefix"])],
        "IsTruncated": "false",
    }

    def get(**params: str) -> dict:
        stream = BytesIO(objects[params["Key"]])
        return {"Body": SimpleNamespace(get_raw_stream=lambda: stream)}

    client.get_object.side_effect = get
    return client


@pytest.mark.asyncio
async def test_private_cos_site_lifecycle(remote: Mock) -> None:
    """A similarly named sibling must survive replacement and deletion."""
    sibling = f"{remote.base.rstrip('/')}2/index.html"
    remote.objects[sibling] = b"other"
    await storage.store_course_site(_PREFIX, _FILES)
    assert await storage.read_course_file(_PREFIX, "assets/file.js") == b"code"
    await storage.replace_course_site(_PREFIX, {"index.html": b"new"})
    assert remote.objects == {sibling: b"other", remote.base + "index.html": b"new"}
    assert all(call.kwargs["ACL"] == "private" for call in remote.put_object.call_args_list)
    await storage.delete_course_site(_PREFIX)
    assert remote.objects == {sibling: b"other"}
    assert all(call.kwargs["Prefix"] == remote.base for call in remote.list_objects.call_args_list)


@pytest.mark.asyncio
async def test_failed_new_upload_rolls_back_without_list(remote: Mock) -> None:
    """Clean up both confirmed PUTs and a PUT whose response was lost."""
    upload = remote.put_object.side_effect

    def write(**kwargs: object) -> None:
        upload(**kwargs)
        if str(kwargs["Key"]).endswith("index.html"):
            raise OSError("lost response")

    remote.put_object.side_effect = write
    with pytest.raises(RuntimeError, match="upload"):
        await storage.store_course_site(_PREFIX, _FILES)
    assert not remote.objects
    remote.list_objects.assert_not_called()


@pytest.mark.asyncio
async def test_cancel_during_cos_put(remote: Mock) -> None:
    """Rollback must run after a delayed thread finishes, not in parallel."""
    started = asyncio.Event()
    finish = Event()
    loop = asyncio.get_running_loop()
    upload = remote.put_object.side_effect

    def paused(**kwargs: object) -> None:
        loop.call_soon_threadsafe(started.set)
        assert finish.wait(timeout=5)
        upload(**kwargs)

    remote.put_object.side_effect = paused
    task = asyncio.create_task(storage.store_course_site(_PREFIX, _FILES))
    await asyncio.wait_for(started.wait(), timeout=5)
    task.cancel()
    loop.call_soon(finish.set)
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not remote.objects
    assert remote.delete_object.called


@pytest.mark.asyncio
async def test_failed_site_replacement_preserves_bundle(remote: Mock) -> None:
    """A failed entry-point update must not leave changed assets or extra files."""
    await storage.store_course_site(_PREFIX, _FILES)
    previous = remote.objects.copy()
    upload = remote.put_object.side_effect

    def write(**kwargs: object) -> None:
        if kwargs["Body"] == b"new index":
            raise OSError("failed")
        upload(**kwargs)

    remote.put_object.side_effect = write
    replacement = {"assets/file.js": b"changed", "extra.js": b"extra", "index.html": b"new index"}
    with pytest.raises(RuntimeError, match="upload"):
        await storage.replace_course_site(_PREFIX, replacement)
    assert remote.objects == previous


@pytest.mark.asyncio
async def test_listing_and_delete_failures_are_visible(remote: Mock) -> None:
    """Do not touch any files on incomplete inventory; try all known keys on delete."""
    await storage.store_course_site(_PREFIX, _FILES)
    inventory = remote.list_objects.side_effect
    remote.list_objects.side_effect = [
        {
            "Contents": [{"Key": remote.base + "index.html"}],
            "IsTruncated": "true",
            "NextMarker": "more",
        },
        OSError("unavailable"),
    ]
    with pytest.raises(RuntimeError, match="listing"):
        await storage.delete_course_site(_PREFIX)
    remote.delete_object.assert_not_called()
    remote.list_objects.side_effect = inventory
    remote.delete_object.side_effect = OSError("unavailable")
    with pytest.raises(RuntimeError, match="delete 2"):
        await storage.delete_course_site(_PREFIX)
    assert remote.delete_object.call_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["none", "short", "transport"])
async def test_cos_stream_closed(remote: Mock, failure: str) -> None:
    """Truncated bodies and interrupted sockets cannot masquerade as missing files."""
    stream = Mock()
    stream.read.return_value = b"abc"
    if failure == "transport":
        stream.read.side_effect = ProtocolError("read failed")
    remote.get_object.side_effect = None
    remote.get_object.return_value = {
        "Body": SimpleNamespace(get_raw_stream=lambda: stream),
        "Content-Length": "4" if failure == "short" else "3",
    }
    if failure == "none":
        assert await storage.read_course_file(_PREFIX, "index.html") == b"abc"
    else:
        with pytest.raises(RuntimeError, match="read"):
            await storage.read_course_file(_PREFIX, "index.html")
    stream.close.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["write", "swap"])
async def test_local_replacement_recovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    """Recover an interrupted prior swap and clean up both file and directory leftovers."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(storage, "local_root", lambda: tmp_path)
    await storage.store_course_site(_PREFIX, {"index.html": b"first"})
    dest = tmp_path / _PREFIX
    previous = tmp_path / f"{_PREFIX}.previous"
    dest.rename(previous)
    if failure == "write":
        with monkeypatch.context() as scoped:
            scoped.setattr(Path, "write_bytes", Mock(side_effect=OSError("disk full")))
            with pytest.raises(OSError, match="disk full"):
                await storage.replace_course_site(_PREFIX, {"index.html": b"second"})
    else:
        rename = Path.rename

        def blocked(self: Path, target: Path) -> Path:
            if self.name.endswith(".replacing"):
                raise OSError("rename failed")
            return rename(self, target)

        with monkeypatch.context() as scoped:
            scoped.setattr(Path, "rename", blocked)
            with pytest.raises(OSError, match="rename failed"):
                await storage.replace_course_site(_PREFIX, {"index.html": b"second"})
    assert (dest / "index.html").read_bytes() == b"first"
    assert not previous.exists()
    assert not (tmp_path / f"{_PREFIX}.replacing").exists()
    await storage.replace_course_site(_PREFIX, {"index.html": b"second"})
    assert await storage.read_course_file(_PREFIX, "index.html") == b"second"
    leftover = tmp_path / f"{_PREFIX}.replacing"
    leftover.mkdir()
    (leftover / "index.html").write_bytes(b"stale")
    await storage.delete_course_site(_PREFIX)
    assert not dest.exists()
    assert not leftover.exists()


@pytest.mark.asyncio
async def test_course_host_storage_outage_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """A COS read failure must not look like a missing published page."""
    monkeypatch.setattr(serve, "config", SimpleNamespace(FEATURE_AI_COURSE_RESOURCE=True))
    row = SimpleNamespace(id="course-1", user_id=7, cos_prefix="7/workspace/site", entry_path="index.html")
    with (
        patch(
            "services.library.course_resource_serve.RedisRateLimiter.check_and_record",
            AsyncMock(return_value=(True, 1, "")),
        ),
        patch(
            "services.library.course_resource_serve.course_session_payload",
            AsyncMock(return_value={"user_id": 7, "share_token": "abcdEFGH12345678"}),
        ),
        patch("services.library.course_resource_serve._resource_by_token", AsyncMock(return_value=row)),
        patch("services.library.course_resource_serve.admit_course_viewer", AsyncMock(return_value=None)),
        patch(
            "services.library.course_resource_serve.read_course_file",
            AsyncMock(side_effect=RuntimeError("Course COS read failed")),
        ),
    ):
        response = await serve.handle_course_host_request(_course_request("/abcdEFGH12345678/index.html"))
    assert response.status_code == 503
    assert response.body == b"Course site unavailable"


def _course_request(path: str) -> Request:
    """Build a course-host request with a matching session cookie."""
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [
            (b"host", b"course.mindspringedu.com"),
            (b"cookie", f"{COURSE_COOKIE_NAME}=session-1".encode()),
        ],
        "client": ("127.0.0.1", 123),
        "server": ("course.mindspringedu.com", 443),
    }
    return Request(scope)
