"""Offline team workflow from multipart upload through the real catalog and learner data."""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.pool import StaticPool

from models.domain.auth import User
from models.domain.registry import Base, TrainingCenterJob
from routers.api import training_center_routes as routes
from routers.api import training_center_studio as studio
from services.features.training_center import (
    quiz_bank,
    shared_catalog,
    store,
    studio_library,
    studio_release,
    studio_review,
    studio_upload,
    studio_worker,
    study,
    transcript,
)
from services.features.training_center.course_cover import cover_object_key
from services.features.training_center.course_storage import lesson_key, media_course_id
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.hls_access import parse_hls_playlist
from services.features.training_center.shared_catalog import CATALOG_OBJECT_KEY
from services.features.training_center.studio_content import render_captions
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS
from tests.training_center_quiz_support import quiz_bank as sample_bank

_VIDEO = b"\x00\x00\x00\x18ftypisom0000"
_ROWS = [(i * 1000, f"第{i}句") for i in range(22)]


class Bucket:
    """In-memory COS with conditional catalog writes and real multipart assembly."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.chunks: dict[str, dict[int, bytes]] = {}
        self.block_catalog = False

    def read(self, key: str, **_kwargs: Any) -> bytes | None:
        """Read bytes, including private sidecars."""
        return self.objects.get(key)

    def head(self, key: str) -> dict[str, Any] | None:
        """Return a content-based object version."""
        if key not in self.objects:
            return None
        raw = self.objects[key]
        return {"ETag": hashlib.sha256(raw).hexdigest(), "Content-Length": len(raw)}

    def put(self, raw: bytes, key: str, **kwargs: Any) -> bool:
        """Reject lost updates and simulate a concurrent catalog change."""
        if key == CATALOG_OBJECT_KEY:
            if self.block_catalog:
                return False
            if key in self.objects:
                assert kwargs["if_match"] == (self.head(key) or {})["ETag"]
            else:
                assert kwargs["forbid_overwrite"]
        self.objects[key] = raw
        return True

    def create_multipart_upload(self, **kwargs: Any) -> dict[str, str]:
        """Each upload is private to a unique key."""
        key = kwargs["Key"]
        assert key not in self.chunks
        self.chunks[key] = {}
        return {"UploadId": f"private:{key}"}

    def upload_part(self, **kwargs: Any) -> dict[str, str]:
        """Record parts by index, not arrival time."""
        self.chunks[kwargs["Key"]][kwargs["PartNumber"]] = kwargs["Body"]
        return {"ETag": str(kwargs["PartNumber"])}

    def complete_multipart_upload(self, **kwargs: Any) -> None:
        """Seal the video only after all parts arrive."""
        key = kwargs["Key"]
        parts = kwargs["MultipartUpload"]["Part"]
        self.objects[key] = b"".join(self.chunks[key][part["PartNumber"]] for part in parts)

    def download(self, key: str, path: Path) -> bool:
        """Simulate a different API worker consuming a completed upload."""
        path.write_bytes(self.objects[key])
        return True

    def prepare(self, source: Path, key: str) -> tuple[int, str]:
        """Replace only transcoding, not thumbnail or course access checks."""
        assert source.read_bytes() == self.objects[key]
        image = BytesIO()
        Image.new("RGB", (64, 36), "blue").save(image, format="WEBP")
        thumb = cover_object_key(media_course_id(key) or "", image.getvalue())
        self.objects[thumb] = image.getvalue()
        return 23000, thumb


def _questions(lesson_id: str, source: transcript.Transcript) -> quiz_bank.QuizBank:
    return sample_bank(lesson_id).model_copy(update={"revision": source.revision})


@pytest.fixture(name="bucket")
def _bucket(monkeypatch: pytest.MonkeyPatch) -> Iterator[Bucket]:
    bucket = Bucket()
    shared_catalog.clear_shared_catalog_cache()
    for module in (studio_review, studio_release, shared_catalog, transcript, quiz_bank, store):
        monkeypatch.setattr(module, "get_object_bytes", bucket.read)
    for module in (studio_review, studio_release, shared_catalog, store):
        monkeypatch.setattr(module, "upload_bytes", bucket.put)
    for module in (studio_upload, transcript, shared_catalog):
        monkeypatch.setattr(module, "head_object", bucket.head)
    monkeypatch.setattr(studio_upload, "get_cos_client", lambda: bucket)
    monkeypatch.setattr(studio_worker, "download_file", bucket.download)
    monkeypatch.setattr(studio_worker, "prepare_media", bucket.prepare)
    monkeypatch.setattr(studio_worker, "generate_captions", lambda _, key, ms: render_captions(key, ms, _ROWS))
    monkeypatch.setattr(studio_worker, "generate_quiz", _questions)
    monkeypatch.setattr(studio_release, "verify_hls", lambda key: key in bucket.objects)
    monkeypatch.setattr(study, "load_map", Mock(return_value=None))
    monkeypatch.setattr(study, "load_summary", Mock(return_value=""))
    yield bucket
    shared_catalog.clear_shared_catalog_cache()


@pytest.fixture(name="team")
def _team(monkeypatch: pytest.MonkeyPatch, bucket: Bucket) -> Iterator[tuple[TestClient, User, Bucket]]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        tables = [table for name, table in Base.metadata.tables.items() if name.startswith("training_center_")]
        Base.metadata.create_all(connection, tables=tables)

    @asynccontextmanager
    async def session() -> AsyncIterator[AsyncSession]:
        async with AsyncSession(expire_on_commit=False) as db:
            db.sync_session.bind = engine
            yield db

    for module in (routes, studio, studio_worker, study):
        monkeypatch.setattr(module, "system_rls_session", session)
    monkeypatch.setattr(routes, "check_endpoint_rate_limit", AsyncMock())
    app = FastAPI()
    app.include_router(routes.router)
    user = User(id=23, role="expert")
    app.dependency_overrides[routes.get_current_user] = lambda: user
    with TestClient(app, base_url="http://testserver/certification/center/") as client:
        yield client, user, bucket
    engine.dispose()


def _upload(client: TestClient, course: str, title: str = "Lesson") -> str:
    created = client.post(f"studio/courses/{course}/jobs", json={"title": title, "size": len(_VIDEO), "sort_order": 1})
    assert created.status_code == 200, created.text
    job_id = created.json()["id"]
    response = client.put(f"studio/jobs/{job_id}/parts/1", files={"file": ("lesson.mp4", _VIDEO)})
    assert response.json()["state"] == "queued"
    return job_id


async def _work() -> TrainingCenterJob:
    async with studio_worker.system_rls_session() as db:
        job = await studio_worker.claim(db)
    assert job
    await studio_worker.process_job(job)
    return job


def test_course_metadata_retry_and_publication(team: tuple[TestClient, User, Bucket]) -> None:
    """Only released media can go live, and a failed cover upload can reuse the saved edit token."""
    client, user, _ = team
    body = {"title": "New", "status": "published"}
    assert client.post("courses", json=body).status_code == 409
    course = client.post("courses", json={"title": "Draft"}).json()["id"]
    path = f"courses/{course}"
    assert client.patch(path, json=body).json() == {"detail": "not_ready"}
    before = client.get("program").json()["courses"][0]["edit_revision"]
    assert len(before) == 64
    assert client.patch(path, json={"title": "X", "edit_revision": "invalid"}).status_code == 422
    edit = {"title": "A", "summary": "Text", "sort_order": 2, "edit_revision": before}
    saved = client.patch(path, json=edit).json()
    assert saved["id"] == course and saved["edit_revision"] != before
    assert client.post(f"{path}/cover", files={"file": ("bad.webp", b"bad")}).status_code == 400
    stale = client.patch(path, json=edit)
    assert stale.status_code == 409 and stale.json() == {"detail": "conflict"}
    assert client.patch(path, json={**edit, "edit_revision": saved["edit_revision"]}).json() == saved
    _upload(client, course)
    job = asyncio.run(_work())
    assert client.post(f"studio/jobs/{job.id}/release", json={"version": job.version}).status_code == 200
    assert client.patch(path, json={**body, "edit_revision": saved["edit_revision"]}).status_code == 409
    released = client.get("program").json()["courses"][0]["edit_revision"]
    live = client.patch(path, json={**body, "edit_revision": released}).json()
    assert live["edit_revision"] == client.get("program").json()["courses"][0]["edit_revision"]
    user.role = "teacher"
    assert "edit_revision" not in client.get("program").json()["courses"][0]
    user.role = "expert"
    hidden = client.patch(path, json={"title": "New", "status": "draft", "edit_revision": live["edit_revision"]})
    assert hidden.status_code == 200
    user.role = "teacher"
    assert client.get("program").json()["courses"] == []


def test_imported_course_media_without_studio_jobs(
    team: tuple[TestClient, User, Bucket], monkeypatch: pytest.MonkeyPatch
) -> None:
    """An offline course has real media despite an empty local job queue."""
    client, user, bucket = team
    lessons = [
        {"id": row.lesson_id, "title": row.title, "object_key": row.object_key, "duration_ms": row.duration_ms}
        for row in SECTIONS
    ]
    course = {"id": COURSE_ID, "title": "ZGQ", "lessons": lessons}
    bucket.objects[CATALOG_OBJECT_KEY] = json.dumps({"courses": [course]}).encode()
    first = SECTIONS[0]
    stem = first.object_key[:-4]
    cos = Mock()
    cos.list_objects.side_effect = [
        {"Contents": [{"Key": stem + ".md", "Size": "100"}], "IsTruncated": "true", "NextMarker": "more"},
        {"Contents": [{"Key": stem + ".quiz.json", "Size": 80}, {"Key": stem + ".mindmap.json", "Size": 0}]},
    ]
    monkeypatch.setattr(studio_library, "get_cos_client", lambda: cos)
    assert client.get("studio/jobs").json() == {"items": []}
    assets = f"studio/courses/{COURSE_ID}/assets"
    preview = f"studio/lessons/{first.lesson_id}/preview"
    user.role = "teacher"
    assert client.get(assets).status_code == 403
    assert client.get(f"{preview}/index.m3u8").status_code == 403
    cos.list_objects.assert_not_called()
    user.role = "expert"
    assert client.get("studio/courses/unknown/assets").status_code == 404
    result = client.get(assets)
    assert result.status_code == 200
    rows = result.json()["items"]
    assert len(rows) == len(SECTIONS) == 30
    assert rows[0] == {"id": first.lesson_id, "captions": True, "quiz": True, "mindmap": False}
    assert not rows[1]["captions"] and not rows[1]["quiz"]
    assert cos.list_objects.call_count == 2
    assert cos.list_objects.call_args.kwargs["Delimiter"] == "/"
    assert cos.list_objects.call_args.kwargs["Marker"] == "more"
    assert "object_key" not in result.text and "shared/" not in result.text
    cos.list_objects.side_effect = OSError("offline")
    assert client.get(assets).status_code == 503
    monkeypatch.setattr(studio, "playback_playlist", Mock(return_value="#EXTM3U\n720p/index.m3u8"))
    playlist = parse_hls_playlist(
        '#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:4.0,\nseg00000.ts\n#EXT-X-ENDLIST\n'
    )
    monkeypatch.setattr(studio, "load_hls_playlist", Mock(return_value=playlist))
    opened = AsyncMock(return_value=BytesIO(b"segment"))
    monkeypatch.setattr(studio, "open_segment_body", opened)
    assert "720p/index.m3u8" in client.get(f"{preview}/index.m3u8").text
    assert client.get(f"{preview}/720p/index.m3u8").status_code == 200
    assert client.get(f"{preview}/720p/seg00000.ts").content == b"segment"
    opened.assert_awaited_once_with(stem + "/720p/seg00000.ts")
    for asset in ("bad/key", "720p/seg99999.ts", "source.mp4", "other/index.m3u8"):
        assert client.get(f"{preview}/{asset}").status_code == 404
    assert client.get("studio/lessons/unknown/preview/index.m3u8").status_code == 404
    assert client.get("studio/jobs").json() == {"items": []}
    assert client.get("program").json()["courses"][0]["lessons"][0]["credited_ms"] == 0


def test_draft_media_and_planned_sections_do_not_enable_publish(team: tuple[TestClient, User, Bucket]) -> None:
    """A planned syllabus with one staged cut is still not a playable course."""
    client, _, bucket = team
    section = SECTIONS[0]
    lesson = {
        "id": section.lesson_id,
        "title": section.title,
        "object_key": section.object_key,
        "duration_ms": section.duration_ms,
        "status": "draft",
    }
    course = {"id": COURSE_ID, "title": "ZGQ", "status": "draft", "lessons": [lesson]}
    original = json.dumps({"courses": [course]}).encode()
    bucket.objects[CATALOG_OBJECT_KEY] = original
    item = client.get("program").json()["courses"][0]
    assert {row["status"] for row in item["lessons"]} == {"draft", "planned"}
    body = {"title": "ZGQ", "status": "published", "edit_revision": item["edit_revision"]}
    response = client.patch(f"courses/{COURSE_ID}", json=body)
    assert response.status_code == 409 and response.json() == {"detail": "not_ready"}
    assert bucket.objects[CATALOG_OBJECT_KEY] == original


@pytest.mark.parametrize("change", ["title", "cover_key", "lessons"])
def test_remote_course_edit_conflict(
    team: tuple[TestClient, User, Bucket], monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    """A remote edit before the read or during the conditional PUT must survive a stale author."""
    client, _, bucket = team
    course = client.post("courses", json={"title": "Draft"}).json()["id"]
    _upload(client, course)
    job = asyncio.run(_work())
    assert client.post(f"studio/jobs/{job.id}/release", json={"version": job.version}).status_code == 200
    before = client.get("program").json()["courses"][0]["edit_revision"]
    catalog = json.loads(bucket.objects[CATALOG_OBJECT_KEY])
    row = catalog["courses"][0]
    if change == "lessons":
        row["lessons"][0]["status"] = "draft"
    elif change == "cover_key":
        row["cover_key"] = cover_object_key(course, b"New")
    else:
        row["title"] = "Concurrent"
    newer = json.dumps(catalog).encode()

    def compete(_raw: bytes, key: str, **_kwargs: Any) -> bool:
        bucket.objects[key] = newer
        return False

    if change == "title":
        monkeypatch.setattr(shared_catalog, "upload_bytes", compete)
    else:
        bucket.objects[CATALOG_OBJECT_KEY] = newer
    body = {"title": "Stale", "status": "published", "edit_revision": before}
    response = client.patch(f"courses/{course}", json=body)
    assert response.status_code == 409 and response.json() == {"detail": "conflict"}
    assert bucket.objects[CATALOG_OBJECT_KEY] == newer
    assert client.get("program").json()["courses"][0]["edit_revision"] != before


def test_course_visibility_changed_during_release(
    team: tuple[TestClient, User, Bucket], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A remote publication between preflight and commit must prompt an explicit live release."""
    client, _, bucket = team
    course = client.post("courses", json={"title": "Draft"}).json()["id"]
    _upload(client, course)
    first = asyncio.run(_work())
    assert client.post(f"studio/jobs/{first.id}/release", json={"version": first.version}).status_code == 200
    _upload(client, course)
    second = asyncio.run(_work())
    path = f"studio/jobs/{second.id}"
    review = client.get(f"{path}/review").json()
    review.update(title="Second", sort_order=2)
    for question in review["questions"]:
        question["stem"] = f"Second {question['stem']}"
    version = client.put(f"{path}/review", json=review).json()["version"]
    catalog = json.loads(bucket.objects[CATALOG_OBJECT_KEY])
    del catalog["courses"][0]["status"]  # Old catalogs imply published.
    live = json.dumps(catalog).encode()

    def publish(job: TrainingCenterJob, status: str) -> studio_release.Release:
        release = studio_release.preflight(job, status)
        bucket.objects[CATALOG_OBJECT_KEY] = live
        return release

    with monkeypatch.context() as during:
        during.setattr(studio, "preflight", publish)
        response = client.post(f"{path}/release", json={"version": version, "course_status": "draft"})
        assert response.status_code == 409 and response.json() == {"detail": "conflict"}
    assert bucket.objects[CATALOG_OBJECT_KEY] == live
    assert client.get("program").json()["courses"][0]["status"] == "published"
    for extra in ({}, {"course_status": "draft"}):
        assert client.post(f"{path}/release", json={"version": version, **extra}).status_code == 409
    assert client.post(f"{path}/release", json={"version": version, "course_status": "published"}).status_code == 200
    assert len(json.loads(bucket.objects[CATALOG_OBJECT_KEY])["courses"][0]["lessons"]) == 2


def test_two_courses_review_release_and_study(team: tuple[TestClient, User, Bucket]) -> None:
    """Two authors, independent queues, conflict checks, course visibility and learner playback metadata."""
    client, user, bucket = team
    first, second = [client.post("courses", json={"title": name}).json()["id"] for name in ("一", "二")]
    lesson = _upload(client, first)
    user.id = 34
    other = _upload(client, second)
    assert client.patch(f"courses/{first}", json={"title": "一", "status": "published"}).status_code == 409
    assert client.delete(f"courses/{first}").status_code == 409
    assert client.post("lessons", json={"course_id": first, "title": "VOD"}).status_code == 409
    assert {asyncio.run(_work()).id, asyncio.run(_work()).id} == {lesson, other}
    jobs = client.get("studio/jobs")
    assert {row["state"] for row in jobs.json()["items"]} == {"ready"}
    assert "private:" not in jobs.text and "shared/" not in jobs.text
    assert CATALOG_OBJECT_KEY not in bucket.objects
    path = f"studio/jobs/{lesson}"
    review = client.get(f"{path}/review").json()
    assert len(review["questions"]) == 20
    assert client.get(f"{path}/thumbnail").headers["content-type"] == "image/webp"
    review.update(title="修改", sort_order=2)
    review["cues"][1]["text"] = "修改字幕"
    saved = client.put(f"{path}/review", json=review)
    assert saved.status_code == 200, saved.text
    assert client.put(f"{path}/review", json=review).status_code == 409
    version = {"version": saved.json()["version"]}
    assert client.post(f"{path}/cover", json=version).status_code == 200
    bucket.block_catalog = True
    assert client.post(f"{path}/release", json=version).status_code == 503
    assert CATALOG_OBJECT_KEY not in bucket.objects
    bucket.block_catalog = False
    assert client.post(f"{path}/release", json=version).status_code == 200
    assert client.post(f"{path}/release", json=version).status_code == 409
    assert client.put(f"{path}/review", json={**review, "version": version["version"] + 1}).status_code == 409
    user.role = "teacher"
    assert client.get("program").json()["courses"] == []
    assert client.get(f"lessons/{lesson}/study").status_code == 404
    user.role = "superadmin"
    assert client.patch(f"courses/{first}", json={"title": "一", "status": "published"}).status_code == 200
    other_path = f"studio/jobs/{other}"
    other_version = client.get(f"{other_path}/review").json()["version"]
    assert client.post(f"{other_path}/release", json={"version": other_version}).status_code == 200
    assert len(json.loads(bucket.objects[CATALOG_OBJECT_KEY])["courses"]) == 2
    user.role = "teacher"
    courses = client.get("program").json()["courses"]
    assert len(courses) == 1 and courses[0]["cover_url"]
    assert courses[0]["lessons"][0]["title"] == "修改"
    assert courses[0]["lessons"][0]["quiz_required"]
    assert client.get(f"lessons/{lesson}/study").json()["cues"][1]["text"] == "修改字幕"
    assert quiz_bank.load_quiz(lesson, lesson_key(first, f"{lesson}.mp4"), 23000)
    for target in ("studio/jobs", f"{path}/review", f"{path}/thumbnail"):
        assert client.get(target).status_code == 403


def test_retry_and_duplicate_questions(team: tuple[TestClient, User, Bucket], monkeypatch: pytest.MonkeyPatch) -> None:
    """Failed quiz calls do not discard captions; a repeated bank cannot enter the same course."""
    client, _, _ = team
    course = client.post("courses", json={"title": "Test"}).json()["id"]
    first = _upload(client, course)
    monkeypatch.setattr(studio_worker, "generate_quiz", Mock(side_effect=TrainingCenterError("quiz_failed")))
    asyncio.run(_work())
    item = client.get("studio/jobs").json()["items"][0]
    assert item["state"] == "failed" and item["has_captions"] and not item["has_quiz"]
    assert client.post(f"studio/jobs/{first}/retry", json={"version": item["version"]}).status_code == 200
    monkeypatch.setattr(studio_worker, "generate_quiz", _questions)
    download = Mock(wraps=studio_worker.download_file)
    monkeypatch.setattr(studio_worker, "download_file", download)
    ready = asyncio.run(_work())
    download.assert_not_called()
    assert client.post(f"studio/jobs/{first}/release", json={"version": ready.version}).status_code == 200
    second = _upload(client, course)
    ready = asyncio.run(_work())
    response = client.post(f"studio/jobs/{second}/release", json={"version": ready.version})
    assert response.status_code == 400 and response.json()["detail"] == "duplicate_question"


def test_manual_captions_with_private_preview(
    team: tuple[TestClient, User, Bucket], monkeypatch: pytest.MonkeyPatch
) -> None:
    """ASR downtime still permits review, timed manual captions, and quiz-only processing."""
    client, user, _ = team
    course = client.post("courses", json={"title": "Test"}).json()["id"]
    job_id = _upload(client, course)
    path = f"studio/jobs/{job_id}"
    monkeypatch.setattr(studio_worker, "generate_captions", Mock(side_effect=TrainingCenterError("asr_failed")))
    failed = asyncio.run(_work())
    assert failed.state == "failed" and failed.duration_ms and not failed.caption_digest
    playlist = parse_hls_playlist(
        '#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:23.0,\nseg00000.ts\n#EXT-X-ENDLIST\n'
    )
    monkeypatch.setattr(studio, "load_hls_playlist", Mock(return_value=playlist))
    monkeypatch.setattr(studio, "read_hls_key", Mock(return_value=bytes(16)))
    opened = AsyncMock(return_value=BytesIO(b"encrypted-segment"))
    monkeypatch.setattr(studio, "open_segment_body", opened)
    assert client.get(f"{path}/preview/index.m3u8").text.startswith("#EXTM3U")
    assert client.get(f"{path}/preview/key").content == bytes(16)
    assert client.get(f"{path}/preview/seg00001.ts").status_code == 404
    assert client.get(f"{path}/preview/lesson.mp4").status_code == 404
    assert client.get(f"{path}/preview/seg00000.ts").content == b"encrypted-segment"
    opened.assert_awaited_once_with(f"{lesson_key(course, f'{job_id}.mp4')[:-4]}/seg00000.ts")
    user.role = "teacher"
    assert client.get(f"{path}/preview/key").status_code == 403
    user.role = "expert"
    body = client.get(f"{path}/review").json()
    body.update(title="Corrected", sort_order=1, cues=[{"start_ms": ms, "text": text} for ms, text in _ROWS])
    assert client.put(f"{path}/review", json={**body, "cues": body["cues"][::-1]}).status_code == 400
    assert client.put(f"{path}/review", json=body).json()["state"] == "queued"
    assert asyncio.run(_work()).state == "ready"


def test_concurrent_course_release_preserves_other_edits(
    team: tuple[TestClient, User, Bucket], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A competing catalog PUT is merged on a fresh version without repeating the new lesson."""
    client, _, bucket = team
    first, second = [client.post("courses", json={"title": name}).json()["id"] for name in ("A", "B")]
    _upload(client, first)
    job = asyncio.run(_work())
    assert client.post(f"studio/jobs/{job.id}/release", json={"version": job.version}).status_code == 200
    _upload(client, second)
    job = asyncio.run(_work())
    original = bucket.objects[CATALOG_OBJECT_KEY]

    def compete(raw: bytes, key: str, **kwargs: Any) -> bool:
        if bucket.objects[key] == original:
            newer = json.loads(original)
            newer["courses"][0]["title"] = "Updated"
            bucket.objects[key] = json.dumps(newer).encode()
            return False
        return bucket.put(raw, key, **kwargs)

    monkeypatch.setattr(shared_catalog, "upload_bytes", compete)
    assert client.post(f"studio/jobs/{job.id}/release", json={"version": job.version}).status_code == 200
    courses = json.loads(bucket.objects[CATALOG_OBJECT_KEY])["courses"]
    assert [(row["title"], len(row["lessons"])) for row in courses] == [("Updated", 1), ("B", 1)]


def test_retry_upload_reservation(team: tuple[TestClient, User, Bucket], monkeypatch: pytest.MonkeyPatch) -> None:
    """Retrying a lost POST reuses the same upload even if the course is now at capacity."""
    client, user, bucket = team
    course = client.post("courses", json={"title": "Draft"}).json()["id"]
    path = f"studio/courses/{course}/jobs"
    details = {"title": "Video", "size": len(_VIDEO), "sort_order": 1, "request_id": "same-request-1234"}
    first = client.post(path, json=details)
    assert first.status_code == 200
    monkeypatch.setattr(studio_upload, "MAX_LESSONS", 1)
    assert client.post(path, json=details).json() == first.json()
    assert len(bucket.chunks) == 1
    monkeypatch.setattr(studio_upload, "MAX_LESSONS", 2)
    assert client.post(path, json={**details, "size": 2048}).status_code == 409
    user.id = 55
    second = client.post(path, json=details)
    assert second.status_code == 200 and second.json()["id"] != first.json()["id"]
    assert len(bucket.chunks) == 2


def test_multipart_boundaries_and_permissions(
    team: tuple[TestClient, User, Bucket], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A teammate can review, but not inject bytes into somebody else's upload."""
    client, user, bucket = team
    monkeypatch.setattr(studio_upload, "PART_BYTES", 12)
    course = client.post("courses", json={"title": "Test"}).json()["id"]
    create = f"studio/courses/{course}/jobs"
    details = {"title": "Video", "size": len(_VIDEO), "sort_order": 1}
    assert client.post(create, json={**details, "object_key": "other.mp4"}).status_code == 422
    job = client.post(create, json=details).json()
    path = f"studio/jobs/{job['id']}/parts/"
    first = {"file": ("a.mp4", _VIDEO[:12])}
    last = {"file": ("b.mp4", _VIDEO[12:])}
    assert client.put(path + "2", files=last).status_code == 409
    assert client.put(path + "1", files=last).status_code == 400
    user.id = 55
    assert client.put(path + "1", files=first).status_code == 403
    user.id = 23
    for _ in range(2):
        assert client.put(path + "1", files=first).json()["uploaded"] == 12
    for _ in range(2):
        assert client.put(path + "2", files=last).json()["state"] == "queued"
    assert list(bucket.objects.values()) == [_VIDEO]


@pytest.mark.asyncio
async def test_expired_worker_cannot_overwrite_retry(team: tuple[TestClient, User, Bucket]) -> None:
    """A lost lease becomes actionable by the team instead of silently repaying for ASR."""
    client, _, _ = team
    course = client.post("courses", json={"title": "Lease"}).json()["id"]
    _upload(client, course)
    async with studio_worker.system_rls_session() as db:
        original = await studio_worker.claim(db)
        assert original
        row = await db.get(TrainingCenterJob, original.id)
        assert row
        row.updated_at = datetime.now(UTC) - timedelta(hours=1)
        await db.commit()
        assert not await studio_worker.claim(db)
    stale = client.get("studio/jobs").json()["items"][0]
    assert stale["state"] == "failed" and stale["version"] > original.version
    await studio_worker.process_job(original)
    assert client.get("studio/jobs").json()["items"][0] == stale
