"""HTTP tests for Document Summary session start."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from config.database import get_async_db
from routers.api.doc_summary import router
from services.knowledge.knowledge_package_service import KnowledgePackageService
from utils.auth import get_current_user

app = FastAPI()
app.include_router(router, prefix="/api")


def _make_user(user_id: int = 42) -> SimpleNamespace:
    user = SimpleNamespace()
    user.id = user_id
    user.role = "teacher"
    user.organization_id = 1
    return user


@pytest.fixture(name="client")
def fixture_client() -> TestClient:
    """Return a TestClient bound to the doc summary routes app."""
    return TestClient(app)


@pytest.fixture(autouse=True)
def clear_dependency_overrides() -> Generator[None, None, None]:
    """Reset FastAPI dependency overrides before and after each test."""
    app.dependency_overrides.clear()
    db = AsyncMock()
    app.dependency_overrides[get_async_db] = lambda: db
    with patch("routers.api.doc_summary.session.schedule_module_activity"):
        yield
    app.dependency_overrides.clear()


def test_session_start_requires_auth(client: TestClient) -> None:
    """Unauthenticated session start is rejected."""
    response = client.post("/api/doc-summary/session/start", json={})
    assert response.status_code in (401, 403)


def test_session_start_returns_package_when_create_requested(client: TestClient) -> None:
    """Explicit create_if_missing creates and returns package metadata."""
    app.dependency_overrides[get_current_user] = _make_user
    now = datetime.now(UTC)
    batch = SimpleNamespace(
        id=7,
        name="Test package",
        diagram_id=None,
        source="doc_summary",
        created_at=now,
        updated_at=now,
    )
    with patch("routers.api.doc_summary.session.KnowledgePackageService") as service_cls:
        service = service_cls.return_value
        service.ensure_doc_summary_session = AsyncMock(return_value=batch)
        service.get_package_stats = AsyncMock(return_value={7: {"total": 0, "completed": 0}})
        response = client.post(
            "/api/doc-summary/session/start",
            json={"diagram_title": "My diagram", "create_if_missing": True},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == 7
    assert body["source"] == "doc_summary"
    assert body["status"] == "empty"
    service.ensure_doc_summary_session.assert_awaited_once()
    await_args = service.ensure_doc_summary_session.await_args
    assert await_args is not None
    assert await_args.kwargs["create_if_missing"] is True


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        ((), "empty"),
        (("completed",), "completed"),
        (("failed",), "pending"),
        (("failed", "completed"), "pending"),
        (("processing", "failed", "completed"), "processing"),
        (("pending",), "processing"),
    ],
)
def test_resume_matches_package_list_and_detail(client: TestClient, states: tuple[str, ...], expected: str) -> None:
    """An interrupted replacement leaves the old extract readable without endless polling."""
    app.dependency_overrides[get_current_user] = _make_user
    now = datetime.now(UTC)
    batch = SimpleNamespace(id=7, name="Summary", diagram_id=None, source="doc_summary", created_at=now, updated_at=now)
    documents = [
        SimpleNamespace(
            id=index,
            file_name=f"note-{index}.md",
            file_type="text/markdown",
            file_size=12,
            status=state,
            chunk_count=0,
            error_message=None,
            processing_progress=state,
            processing_progress_percent=100 if state == "completed" else 0,
            doc_metadata={},
            created_at=now,
            updated_at=now,
        )
        for index, state in enumerate(states, start=1)
    ]
    counts = {
        "total": len(states),
        "completed": states.count("completed"),
        "failed": states.count("failed"),
        "processing": states.count("processing") + states.count("pending"),
    }
    with (
        patch.object(KnowledgePackageService, "ensure_doc_summary_session", return_value=batch),
        patch.object(KnowledgePackageService, "get_package", return_value=batch),
        patch.object(KnowledgePackageService, "list_packages", return_value=[batch]),
        patch.object(KnowledgePackageService, "get_package_stats", return_value={7: counts} if states else {}),
        patch.object(KnowledgePackageService, "get_package_documents", return_value=documents),
        patch("services.knowledge.package_wiki_store.list_pages", return_value=[]),
    ):
        resumed = client.post("/api/doc-summary/session/start", json={"package_id": 7})
        listed = client.get("/api/doc-summary/packages")
        detail = client.get("/api/doc-summary/packages/7")
    assert resumed.status_code == listed.status_code == detail.status_code == 200
    package = resumed.json()
    assert package == listed.json()["packages"][0] == detail.json()["package"]
    assert package["status"] == package["rag_status"] == expected
    assert package["wiki_status"] == "disabled"
    assert package["failed_count"] == counts["failed"]
    assert package["processing_count"] == counts["processing"]
    assert package["completed_count"] == counts["completed"]
    assert [row["status"] for row in detail.json()["documents"]] == list(states)


def test_session_start_without_create_returns_not_found(client: TestClient) -> None:
    """Resume-only session start does not create an empty package."""
    app.dependency_overrides[get_current_user] = _make_user
    with patch("routers.api.doc_summary.session.KnowledgePackageService") as service_cls:
        service = service_cls.return_value
        service.ensure_doc_summary_session = AsyncMock(
            side_effect=ValueError("No Document Summary package for this session")
        )
        response = client.post(
            "/api/doc-summary/session/start",
            json={"diagram_title": "My diagram"},
        )
    assert response.status_code == 404
    assert response.json()["detail"] == "No Document Summary package for this session"


def test_session_clear_deletes_package(client: TestClient) -> None:
    """Canvas reset clears the Document Summary package (COS via delete_package)."""
    app.dependency_overrides[get_current_user] = _make_user
    with (
        patch("routers.api.doc_summary.session.KnowledgePackageService") as service_cls,
        patch(
            "routers.api.doc_summary.session.revoke_waiting_handoffs_for_package",
            new_callable=AsyncMock,
            return_value=1,
        ) as revoke_handoffs,
    ):
        service = service_cls.return_value
        service.clear_doc_summary_session = AsyncMock(return_value=True)
        response = client.post(
            "/api/doc-summary/session/clear",
            json={"diagram_id": "diag-1", "package_id": 7},
        )
    assert response.status_code == 200
    assert response.json()["deleted"] is True
    revoke_handoffs.assert_awaited_once_with(42, 7)
    service.clear_doc_summary_session.assert_awaited_once_with(
        diagram_id="diag-1",
        package_id=7,
    )


def test_session_clear_noop_when_missing(client: TestClient) -> None:
    """Clear is idempotent when no Document Summary package is linked."""
    app.dependency_overrides[get_current_user] = _make_user
    with patch("routers.api.doc_summary.session.KnowledgePackageService") as service_cls:
        service = service_cls.return_value
        service.clear_doc_summary_session = AsyncMock(return_value=False)
        response = client.post(
            "/api/doc-summary/session/clear",
            json={"diagram_id": "diag-missing"},
        )
    assert response.status_code == 200
    assert response.json()["deleted"] is False
