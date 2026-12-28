"""Offline course HTTP contracts: privacy, budgets, and learner-supplied fields."""

from contextlib import nullcontext
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from models.domain.auth import User
from routers.api import training_center_routes as routes
from services.features.training_center.errors import TrainingCenterError


@pytest.fixture(name="api")
def _course_api(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, AsyncMock]:
    """Mount only the course router with a test identity and no external services."""
    app = FastAPI()
    app.include_router(routes.router, prefix="/certification/courses")
    app.dependency_overrides[routes.get_current_user] = lambda: User(id=23, role="teacher")
    budget = AsyncMock()
    monkeypatch.setattr(routes, "check_endpoint_rate_limit", budget)
    monkeypatch.setattr(routes, "system_rls_session", nullcontext)
    return TestClient(app, base_url="http://testserver/certification/courses/"), budget


def test_private_course_responses(api: tuple[TestClient, AsyncMock], monkeypatch: pytest.MonkeyPatch) -> None:
    """JSON and directly returned files use the same privacy policy."""
    client, budget = api
    history = AsyncMock(return_value={"items": []})
    monkeypatch.setattr(routes, "list_history", history)
    monkeypatch.setattr(routes, "certificate_pdf", AsyncMock(return_value=b"test"))
    for path in ("history", "certificate.pdf"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"
        assert response.headers["cross-origin-resource-policy"] == "same-origin"
        assert response.headers["x-content-type-options"] == "nosniff"
    history.assert_awaited_once_with(None, 23, author=False, limit=5)
    budget.assert_awaited_with("training_center_get_certificate_pdf", "user:23", max_requests=10, window_seconds=60)


def test_request_budget_before_course_work(api: tuple[TestClient, AsyncMock], monkeypatch: pytest.MonkeyPatch) -> None:
    """The course rate budget is per authenticated user, independent of the lesson."""
    client, budget = api
    load = AsyncMock()
    monkeypatch.setattr(routes, "lesson_study", load)
    budget.side_effect = HTTPException(429)
    for lesson in ("first", "second"):
        assert client.get(f"lessons/{lesson}/study").status_code == 429
    assert budget.await_count == 2
    assert budget.await_args_list[0] == budget.await_args_list[1]
    assert client.get("lessons/first/study", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    load.assert_not_awaited()


def test_rendition_routes(api: tuple[TestClient, AsyncMock], monkeypatch: pytest.MonkeyPatch) -> None:
    """The root and variant routes resolve only course-owned media and keys."""
    client, _ = api
    playlist = AsyncMock(return_value="#EXTM3U")
    key = AsyncMock(return_value=bytes(16))
    monkeypatch.setattr(routes, "lesson_playlist", playlist)
    monkeypatch.setattr(routes, "lesson_key", key)
    root = "lessons/first/media/"
    assert client.get(root + "index.m3u8").status_code == 200
    playlist.assert_awaited_once_with(None, "first", author=False, quality="")
    for quality in ("480p", "720p", "1080p"):
        assert client.get(f"{root}{quality}/index.m3u8").status_code == 200
        playlist.assert_awaited_with(None, "first", author=False, quality=quality)
        assert client.get(f"{root}{quality}/key").content == bytes(16)
        key.assert_awaited_with(None, "first", author=False, quality=quality)
    for name in ("other/index.m3u8", "720p/480p/key", "360p/seg00001.ts"):
        assert client.get(root + name).status_code == 404


def test_playback_input_contract() -> None:
    """Credit and completion are server output, not valid inputs to the watch clock."""
    for fields in (
        {"complete": True},
        {"credited_ms": 1},
        {"position_ms": True},
        {"position_ms": 0.5},
        {"position_ms": -1},
        {"rate_percent": 300},
        {"rate_percent": 0},
        {"release": "false"},
        {"seek": True, "release": True},
    ):
        with pytest.raises(ValidationError):
            routes.BeatBody.model_validate({"session_id": "session-1", "position_ms": 0, **fields})
    with pytest.raises(ValidationError):
        routes.MapJumpBody.model_validate(
            {"session_id": "session-1", "revision": "a" * 64, "node_id": "topic", "position_ms": 0}
        )


def test_quiz_input_and_identity(api: tuple[TestClient, AsyncMock], monkeypatch: pytest.MonkeyPatch) -> None:
    """A learner may submit only a choice and the current question token."""
    client, budget = api
    endpoint = "lessons/first/quiz"
    quiz = AsyncMock(return_value={"total": 20, "correct": 0})
    monkeypatch.setattr(routes, "lesson_quiz", quiz)
    response = client.post(endpoint)
    assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
    quiz.assert_awaited_once_with(None, 23, "first", None)
    budget.assert_awaited_once_with("training_center_post_lesson_quiz", "user:23", max_requests=60, window_seconds=60)
    answer = {"token": "0" * 32, "choice": 0}
    for extra in ({"choice": True}, {"choice": 4}, {"token": ""}, {"user_id": 9}, {"complete": True}, {"score": 20}):
        assert client.post(endpoint, json={**answer, **extra}).status_code == 422
    assert quiz.await_count == 1
    for code, status in (("quiz_locked", 403), ("quiz_changed", 409), ("quiz_unavailable", 503)):
        quiz.side_effect = TrainingCenterError(code)
        response = client.post(endpoint, json=answer)
        assert response.status_code == status and response.json() == {"detail": code}
