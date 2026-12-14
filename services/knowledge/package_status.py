"""Build File Center and Document Summary package responses from live counts."""

from models.domain.knowledge_space import DocumentBatch
from models.responses import PackageResponse
from services.knowledge.package_pipeline_status import WIKI_STATUS_DISABLED, count_wiki_pages, derive_wiki_status
from services.knowledge.package_rag_scope import PERSONAL_KNOWLEDGE_SOURCES


def derive_package_status(total: int, completed: int, processing_count: int = 0) -> str:
    """Only active work warrants polling; failed sources are counted separately."""
    if total == 0:
        return "empty"
    if completed >= total:
        return "completed"
    if processing_count > 0:
        return "processing"
    return "pending"


def package_to_response(
    package: DocumentBatch,
    user_id: int,
    counts: dict[str, int],
) -> PackageResponse:
    """Use the same counts and pipeline state for session, list and detail."""
    document_count = counts.get("total", 0)
    completed_count = counts.get("completed", 0)
    processing_count = counts.get("processing", 0)
    available_count = counts.get("available", completed_count)
    status = derive_package_status(document_count, completed_count, processing_count)
    if package.source == "doc_summary":
        pages = 0
        wiki_status = WIKI_STATUS_DISABLED
    else:
        pages = count_wiki_pages(user_id, package.id)
        wiki_status = derive_wiki_status(completed_count, pages)
    return PackageResponse(
        id=package.id,
        name=package.name,
        diagram_id=package.diagram_id,
        source=package.source,
        status=status,
        document_count=document_count,
        completed_count=completed_count,
        processing_count=processing_count,
        failed_count=counts.get("failed", 0),
        personal_rag_ready=package.source in PERSONAL_KNOWLEDGE_SOURCES and 0 < document_count == available_count,
        rag_status=status,
        wiki_page_count=pages,
        wiki_status=wiki_status,
        created_at=package.created_at.isoformat(),
        updated_at=package.updated_at.isoformat(),
    )
