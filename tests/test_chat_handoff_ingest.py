"""Additional tests for chat-handoff ingest and doc summary session validation."""

from __future__ import annotations

from collections.abc import Generator
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from config.database import get_async_db
from routers.api.knowledge_space.chat_handoff import router as chat_router
from routers.api.doc_summary import router as doc_router
from services.knowledge.chat_handoff_service import ChatHandoffClaim, ChatHandoffRecord
from services.knowledge.doc_summary_limits import DocSummaryContentTooLongError
from utils.auth import get_current_user

app = FastAPI()
app.include_router(doc_router, prefix="/api")
app.include_router(chat_router, prefix="/api/knowledge-space")


def _make_user(user_id: int = 42) -> SimpleNamespace:
    user = SimpleNamespace()
    user.id = user_id
    user.role = "teacher"
    user.organization_id = 1
    return user


@pytest.fixture(name="client")
def fixture_client() -> TestClient:
    """Return a TestClient bound to the doc summary and chat handoff routes."""
    return TestClient(app)


@pytest.fixture(autouse=True)
def clear_dependency_overrides() -> Generator[None, None, None]:
    """Keep HTTP tests independent of the configured database and Redis."""
    app.dependency_overrides.clear()
    app.dependency_overrides[get_async_db] = object
    with patch("routers.api.knowledge_space.chat_handoff.check_endpoint_rate_limit", new_callable=AsyncMock):
        yield
    app.dependency_overrides.clear()


def test_session_start_rejects_unknown_package_id(client: TestClient) -> None:
    """Invalid package_id returns 400 instead of creating a duplicate package."""
    app.dependency_overrides[get_current_user] = _make_user
    with patch("routers.api.doc_summary.session.KnowledgePackageService") as service_cls:
        service = service_cls.return_value
        service.ensure_doc_summary_session = AsyncMock(side_effect=ValueError("Package 999 not found or access denied"))
        response = client.post(
            "/api/doc-summary/session/start",
            json={"package_id": 999},
        )
    assert response.status_code == 400


def test_chat_handoff_ingest_rejects_used_code(client: TestClient) -> None:
    """Ingest rejects pairing codes that are no longer waiting."""
    app.dependency_overrides[get_current_user] = _make_user
    record = ChatHandoffRecord(user_id=42, package_id=3, status="done", document_id=1)
    with (
        patch(
            "routers.api.knowledge_space.chat_handoff.claim_handoff_for_ingest",
            new_callable=AsyncMock,
        ) as claim,
        patch("routers.api.knowledge_space.chat_handoff.load_handoff", new_callable=AsyncMock) as load,
    ):
        claim.return_value = None
        load.return_value = record
        response = client.post(
            "/api/doc-summary/chat-handoff/ingest",
            json={
                "code": "123456",
                "platform": "wechat",
                "chat_title": "Test chat",
                "content": "hello",
            },
        )
    assert response.status_code == 409


def test_chat_handoff_ingest_success(client: TestClient) -> None:
    """Successful ingest adds transcript to package without starting indexing."""
    app.dependency_overrides[get_current_user] = _make_user

    record = ChatHandoffClaim(code="123456", user_id=42, package_id=3, received_payload="original claim")
    document = SimpleNamespace(
        id=88,
        file_name="chat.md",
        file_type="text/markdown",
        file_size=10,
        status="pending",
        chunk_count=0,
        error_message=None,
        processing_progress=None,
        processing_progress_percent=0,
        doc_metadata={},
        created_at=SimpleNamespace(isoformat=lambda: "2026-01-01T00:00:00"),
        updated_at=SimpleNamespace(isoformat=lambda: "2026-01-01T00:00:00"),
    )
    batch = SimpleNamespace(id=3, source="canvas")
    with (
        patch(
            "routers.api.knowledge_space.chat_handoff.claim_handoff_for_ingest",
            new_callable=AsyncMock,
        ) as claim,
        patch("routers.api.knowledge_space.chat_handoff.update_handoff_status", new_callable=AsyncMock) as update,
        patch("routers.api.knowledge_space.chat_handoff.KnowledgePackageService") as service_cls,
    ):
        claim.return_value = record
        service = service_cls.return_value
        service.get_package = AsyncMock(return_value=batch)
        service.add_text_source = AsyncMock(return_value=document)
        response = client.post(
            "/api/doc-summary/chat-handoff/ingest",
            json={
                "code": "123456",
                "platform": "wechat",
                "chat_title": "Test chat",
                "content": "Alice: hi",
                "source_export_name": "chat.txt",
            },
        )
    assert response.status_code == 200
    assert response.json()["status"] == "pending"
    update.assert_awaited_once_with(record, "done", 88)
    service.add_text_source.assert_awaited_once()
    await_args = service.add_text_source.await_args
    assert await_args is not None
    add_kwargs = await_args.kwargs
    assert "handoff_code" not in add_kwargs["extra_metadata"]
    assert add_kwargs["extra_metadata"]["source_export_name"] == "chat.txt"


def test_chat_handoff_ingest_wecom_platform(client: TestClient) -> None:
    """WeCom platform maps to wecom ingest_source metadata."""
    app.dependency_overrides[get_current_user] = _make_user

    record = ChatHandoffClaim(code="654321", user_id=42, package_id=3, received_payload="wecom claim")
    document = SimpleNamespace(
        id=89,
        file_name="wecom-chat.md",
        file_type="text/markdown",
        file_size=10,
        status="processing",
        chunk_count=0,
        error_message=None,
        processing_progress="queued",
        processing_progress_percent=0,
        doc_metadata={},
        created_at=SimpleNamespace(isoformat=lambda: "2026-01-01T00:00:00"),
        updated_at=SimpleNamespace(isoformat=lambda: "2026-01-01T00:00:00"),
    )
    batch = SimpleNamespace(id=3, source="doc_summary")
    with (
        patch(
            "routers.api.knowledge_space.chat_handoff.claim_handoff_for_ingest",
            new_callable=AsyncMock,
        ) as claim,
        patch("routers.api.knowledge_space.chat_handoff.update_handoff_status", new_callable=AsyncMock) as update,
        patch("routers.api.knowledge_space.chat_handoff.KnowledgePackageService") as service_cls,
        patch("routers.api.knowledge_space.chat_handoff.DocSummaryIngestService") as ingest_cls,
    ):
        claim.return_value = record
        service = service_cls.return_value
        service.get_package = AsyncMock(return_value=batch)
        ingest_cls.return_value.ingest_text = AsyncMock(return_value=document)
        response = client.post(
            "/api/doc-summary/chat-handoff/ingest",
            json={
                "code": "654321",
                "platform": "wecom",
                "chat_title": "WeCom group",
                "content": "Alice: hi",
            },
        )
    assert response.status_code == 200
    update.assert_awaited_once_with(record, "done", 89)
    await_args = ingest_cls.return_value.ingest_text.await_args
    assert await_args is not None
    assert await_args.kwargs["source_kind"] == "wecom"


@pytest.mark.parametrize(
    ("body", "package", "error", "expected"),
    [
        ({"messages": [{"text": "   "}]}, SimpleNamespace(source="canvas"), None, 400),
        ({"content": "hi"}, None, None, 404),
        ({"content": "hi"}, RuntimeError("lookup unavailable"), None, 500),
        ({"content": "hi"}, SimpleNamespace(source="doc_summary"), DocSummaryContentTooLongError(900001), 413),
        ({"content": "hi"}, SimpleNamespace(source="doc_summary"), OSError("storage failure"), 500),
    ],
)
def test_post_claim_failure_finishes_ingest(client: TestClient, body, package, error, expected: int) -> None:
    """Every path out of a claimed ingest publishes one failure for that claim."""
    app.dependency_overrides[get_current_user] = _make_user
    record = ChatHandoffClaim(code="123456", user_id=42, package_id=3, received_payload="original claim")
    with (
        patch("routers.api.knowledge_space.chat_handoff.claim_handoff_for_ingest", return_value=record),
        patch("routers.api.knowledge_space.chat_handoff.update_handoff_status") as update,
        patch("routers.api.knowledge_space.chat_handoff.KnowledgePackageService") as service_cls,
        patch("routers.api.knowledge_space.chat_handoff.DocSummaryIngestService") as ingest_cls,
    ):
        service_cls.return_value.get_package = AsyncMock(side_effect=[package])
        ingest_cls.return_value.ingest_text = AsyncMock(side_effect=error)
        response = client.post(
            "/api/doc-summary/chat-handoff/ingest",
            json={"code": record.code, "platform": "wechat", "chat_title": "Chat", **body},
        )
    assert response.status_code == expected
    update.assert_awaited_once_with(record, "failed")


def test_empty_transcript_never_claims_code(client: TestClient) -> None:
    """Request validation rejects an empty transcript before consuming a code."""
    app.dependency_overrides[get_current_user] = _make_user
    with patch("routers.api.knowledge_space.chat_handoff.claim_handoff_for_ingest") as claim:
        response = client.post(
            "/api/doc-summary/chat-handoff/ingest",
            json={"code": "123456", "platform": "wechat", "chat_title": "Chat", "content": "  "},
        )
    assert response.status_code == 422
    claim.assert_not_awaited()
