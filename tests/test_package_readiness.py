"""File Center selection uses published versions, while progress tracks replacement uploads."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.knowledge_space import DocumentBatch, KnowledgeDocument
from models.requests.requests_knowledge_space import PackageUpdateRequest
from routers.api.knowledge_space import packages
from services.knowledge.knowledge_package_service import KnowledgePackageService


@pytest.mark.asyncio
async def test_stats_count_available_sources_in_one_grouped_query() -> None:
    """Compile the production PostgreSQL query offline and verify the returned per-batch counts."""
    db = AsyncMock(spec=AsyncSession)
    result = MagicMock()
    result.all.return_value = [(7, 3, 1, 1, 1, 3), (8, 2, 1, 0, 1, 1)]
    db.execute.return_value = result
    service = KnowledgePackageService(db, 42)
    assert await service.get_package_stats([]) == {}
    assert await service.get_package_stats([7, 8]) == {
        7: {"total": 3, "completed": 1, "processing": 1, "failed": 1, "available": 3},
        8: {"total": 2, "completed": 1, "processing": 0, "failed": 1, "available": 1},
    }
    db.execute.assert_awaited_once()
    query = db.execute.await_args.args[0].compile(dialect=postgresql.dialect())
    assert "GROUP BY knowledge_documents.batch_id" in str(query)
    assert "vibeflow_revision" in query.params.values()
    assert {"vibeflow": True} in query.params.values()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("source", "state", "metadata", "available", "ready"),
    [
        ("knowledge_space", "processing", {"vibeflow_revision": "old"}, 2, True),
        ("canvas", "failed", {"vibeflow": True}, 2, True),
        ("chrome_extension", "pending", {"vibeflow": True, "vibeflow_revision": "old"}, 2, True),
        ("knowledge_space", "completed", None, 2, True),
        ("knowledge_space", "processing", None, 1, False),
        ("knowledge_space", "pending", {"vibeflow": False}, 1, False),
        ("knowledge_space", "failed", {"vibeflow_revision": ""}, 1, False),
        ("knowledge_space", "failed", {"vibeflow": "true"}, 1, False),
        ("doc_summary", "failed", {"vibeflow": True}, 2, False),
        (None, "completed", None, 2, False),
        ("knowledge_space", None, None, 0, False),
    ],
)
async def test_package_readiness_matches_across_endpoints(
    source: str | None, state: str | None, metadata: dict | None, available: int, ready: bool
) -> None:
    """List, detail and rename agree without misreporting progress or changing individual statuses."""
    now = datetime.now(UTC)
    package = DocumentBatch(id=7, name="Notes", source=source, created_at=now, updated_at=now)
    user = User(id=42)
    states = ["completed", state] if state else []
    documents = [
        KnowledgeDocument(
            id=index,
            batch_id=7,
            file_name=f"{index}.md",
            file_type="text/markdown",
            file_size=12,
            status=status,
            doc_metadata=metadata if index == 2 else {"vibeflow": True},
            chunk_count=1,
            created_at=now,
            updated_at=now,
        )
        for index, status in enumerate(states, start=1)
    ]
    completed = states.count("completed")
    processing = states.count("processing") + states.count("pending")
    failed = states.count("failed")
    db = AsyncMock(spec=AsyncSession)
    result = MagicMock()
    result.all.return_value = [(7, len(states), completed, processing, failed, available)] if states else []
    db.execute.return_value = result
    with (
        patch.object(KnowledgePackageService, "list_packages", return_value=[package]),
        patch.object(KnowledgePackageService, "get_package", return_value=package),
        patch.object(KnowledgePackageService, "update_package", return_value=package),
        patch.object(KnowledgePackageService, "get_package_documents", return_value=documents),
        patch("services.knowledge.package_wiki_store.list_pages", return_value=[]),
        patch("services.knowledge.package_wiki_store.read_index", return_value=[]),
    ):
        listed = await packages.list_packages(user, db)
        detail = await packages.get_package(7, user, db)
        renamed = await packages.update_package(7, PackageUpdateRequest(name="Notes"), user, db)

    assert listed.packages == [detail.package] == [renamed]
    assert detail.package.personal_rag_ready is ready
    assert detail.package.document_count == len(states)
    assert detail.package.completed_count == completed
    assert detail.package.processing_count == processing
    assert detail.package.failed_count == failed
    assert [doc.status for doc in detail.documents] == states
    if processing:
        assert detail.package.status == "processing"
    if failed:
        assert detail.package.status == "pending"
