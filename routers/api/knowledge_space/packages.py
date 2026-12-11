"""
Knowledge Space Packages Router (File Center)
=============================================

Zotero-like packages: a named collection of sources scoped to one diagram.
Sources are chunked and indexed exactly like ordinary Knowledge Space
documents, then used to scope RAG retrieval for that diagram's completion.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import logging
import os
import tempfile
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from config.settings import config
from models.domain.auth import User
from models.domain.knowledge_space import DocumentBatch, KnowledgeDocument
from models.requests.requests_knowledge_space import (
    PackageCreateRequest,
    PackageIngestTextRequest,
    PackageIngestWebRequest,
    PackageIngestWebUrlRequest,
    PackageUpdateRequest,
)
from models.responses import (
    DocumentResponse,
    PackageDetailResponse,
    PackageListResponse,
    PackageResponse,
)
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from services.knowledge import package_wiki_store
from services.knowledge.audio_hosting import resolve_audio_path
from services.knowledge.doc_summary_ingest import DOC_SUMMARY_SOURCE, DocSummaryIngestService
from services.knowledge.doc_summary_limits import (
    DocSummaryContentTooLongError,
    content_too_long_detail,
)
from services.knowledge.knowledge_package_service import KnowledgePackageService
from services.knowledge.knowledge_space_service import KnowledgeSpaceService
from services.knowledge.package_pipeline_status import (
    WIKI_STATUS_DISABLED,
    count_wiki_pages,
    derive_document_rag_status,
    derive_document_wiki_statuses,
    derive_wiki_status,
)
from services.knowledge.package_rag_scope import PERSONAL_KNOWLEDGE_SOURCES
from services.knowledge.url_page_fetch import fallback_title_from_url, fetch_url_page_text
from services.monitoring.module_activity import schedule_module_activity
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS
from tasks.knowledge_space_tasks import process_document_task
from utils.auth import get_current_user
from utils.chinese_language_policy import guard_user_visible

logger = logging.getLogger(__name__)

router = APIRouter()


def _document_to_response(
    doc: KnowledgeDocument,
    *,
    rag_status: Optional[str] = None,
    wiki_status: Optional[str] = None,
) -> DocumentResponse:
    metadata = doc.doc_metadata or {}
    resolved_rag = rag_status or derive_document_rag_status(doc.status)
    extract_chars = metadata.get("extract_char_count")
    extract_char_count = int(extract_chars) if isinstance(extract_chars, int) else None
    ingest_raw = metadata.get("ingest_source")
    ingest_source = ingest_raw if isinstance(ingest_raw, str) else None
    return DocumentResponse(
        id=doc.id,
        file_name=doc.file_name,
        file_type=doc.file_type,
        file_size=doc.file_size,
        status=doc.status,
        chunk_count=doc.chunk_count,
        error_message=doc.error_message,
        processing_progress=doc.processing_progress,
        processing_progress_percent=doc.processing_progress_percent or 0,
        chunking_engine=metadata.get("chunking_engine"),
        chunking_mode=metadata.get("chunking_mode"),
        rag_status=resolved_rag,
        wiki_status=wiki_status,
        extract_char_count=extract_char_count,
        ingest_source=ingest_source,
        created_at=doc.created_at.isoformat(),
        updated_at=doc.updated_at.isoformat(),
    )


def _documents_to_responses(
    user_id: int,
    package_id: int,
    documents: List[KnowledgeDocument],
    *,
    package_source: Optional[str] = None,
) -> List[DocumentResponse]:
    if package_source == DOC_SUMMARY_SOURCE:
        wiki_statuses = {doc.id: WIKI_STATUS_DISABLED for doc in documents}
    else:
        wiki_statuses = derive_document_wiki_statuses(user_id, package_id, documents)
    return [
        _document_to_response(
            doc,
            wiki_status=wiki_statuses.get(doc.id),
        )
        for doc in documents
    ]


def _package_document_response(
    user_id: int,
    package_id: int,
    document: KnowledgeDocument,
    *,
    package_source: Optional[str] = None,
) -> DocumentResponse:
    if package_source == DOC_SUMMARY_SOURCE:
        wiki_status = WIKI_STATUS_DISABLED
    else:
        wiki_status = derive_document_wiki_statuses(user_id, package_id, [document]).get(document.id)
    return _document_to_response(document, wiki_status=wiki_status)


def _live_document_counts(documents: List[KnowledgeDocument]) -> tuple[int, int, int, int]:
    """Return total, completed, still-working, and failed counts."""
    completed = 0
    processing = 0
    failed = 0
    for document in documents:
        if document.status == "completed":
            completed += 1
        elif document.status == "failed":
            failed += 1
        elif document.status in ("pending", "processing"):
            processing += 1
    return len(documents), completed, processing, failed


def _derive_status(total: int, completed: int, processing_count: int = 0) -> str:
    """Derive a package status from its live source counts."""
    if total == 0:
        return "empty"
    if completed >= total:
        return "completed"
    if processing_count > 0:
        return "processing"
    return "pending"


def _package_to_response(
    package: DocumentBatch,
    user_id: int,
    document_count: int,
    completed_count: int,
    processing_count: int = 0,
    failed_count: int = 0,
) -> PackageResponse:
    rag_status = _derive_status(document_count, completed_count, processing_count)
    pages = count_wiki_pages(user_id, package.id)
    if package.source == DOC_SUMMARY_SOURCE:
        wiki_status = WIKI_STATUS_DISABLED
    else:
        wiki_status = derive_wiki_status(completed_count, pages)
    return PackageResponse(
        id=package.id,
        name=package.name,
        diagram_id=package.diagram_id,
        source=package.source,
        status=rag_status,
        document_count=document_count,
        completed_count=completed_count,
        processing_count=processing_count,
        failed_count=failed_count,
        rag_status=rag_status,
        wiki_page_count=pages,
        wiki_status=wiki_status,
        created_at=package.created_at.isoformat(),
        updated_at=package.updated_at.isoformat(),
    )


@router.post("/packages")
async def create_package(
    request: PackageCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Create a named package, optionally linked to a diagram."""
    service = KnowledgePackageService(db, current_user.id)
    try:
        package = await service.create_package(
            name=request.name,
            diagram_id=request.diagram_id,
            source=request.source,
        )
        return _package_to_response(package, current_user.id, document_count=0, completed_count=0)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except DATABASE_ERRORS as e:
        logger.error("[FileCenter] Create package failed for user %s: %s", current_user.id, e)
        raise HTTPException(status_code=500, detail="Create package failed") from e


@router.get("/packages")
async def list_packages(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """List the user's named packages."""
    service = KnowledgePackageService(db, current_user.id)
    packages = await service.list_packages()

    stats = await service.get_package_stats([package.id for package in packages])
    items: List[PackageResponse] = []
    for package in packages:
        row = stats.get(package.id, {})
        items.append(
            _package_to_response(
                package,
                current_user.id,
                document_count=row.get("total", 0),
                completed_count=row.get("completed", 0),
                processing_count=row.get("processing", 0),
                failed_count=row.get("failed", 0),
            )
        )

    return PackageListResponse(
        packages=items,
        total=len(items),
        wiki_compile_enabled=config.FILE_CENTER_WIKI_COMPILE,
    )


@router.get("/packages/{package_id}")
async def get_package(
    package_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Get a package and its sources."""
    service = KnowledgePackageService(db, current_user.id)
    package = await service.get_package(package_id)
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")

    documents = await service.get_package_documents(package_id)
    total, completed, processing, failed = _live_document_counts(documents)
    return PackageDetailResponse(
        package=_package_to_response(
            package,
            current_user.id,
            document_count=total,
            completed_count=completed,
            processing_count=processing,
            failed_count=failed,
        ),
        documents=_documents_to_responses(
            current_user.id,
            package_id,
            documents,
            package_source=package.source,
        ),
    )


@router.put("/packages/{package_id}")
async def update_package(
    package_id: int,
    request: PackageUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Rename a package or relink it to a diagram."""
    service = KnowledgePackageService(db, current_user.id)
    try:
        package = await service.update_package(
            package_id,
            name=request.name,
            diagram_id=request.diagram_id,
        )
        documents = await service.get_package_documents(package_id)
        total, completed, processing, failed = _live_document_counts(documents)
        return _package_to_response(
            package,
            current_user.id,
            document_count=total,
            completed_count=completed,
            processing_count=processing,
            failed_count=failed,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except DATABASE_ERRORS as e:
        logger.error("[FileCenter] Update package %s failed: %s", package_id, e)
        raise HTTPException(status_code=500, detail="Update package failed") from e


@router.delete("/packages/{package_id}")
async def delete_package(
    package_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Delete a package and all of its sources."""
    service = KnowledgePackageService(db, current_user.id)
    try:
        await service.delete_package(package_id)
        return {"message": "Package deleted successfully"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except BACKGROUND_INFRA_ERRORS as e:
        logger.error("[FileCenter] Delete package %s failed: %s", package_id, e)
        raise HTTPException(status_code=500, detail="Delete package failed") from e


@router.post("/packages/{package_id}/documents/upload")
async def upload_package_document(
    package_id: int,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Upload a file source into a package without starting indexing."""
    package_service = KnowledgePackageService(db, current_user.id)
    package = await package_service.get_package(package_id)
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")

    ks_service = KnowledgeSpaceService(db, current_user.id)
    try:
        if not file.filename:
            raise HTTPException(status_code=400, detail="Filename is required")

        with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
            content = await file.read()
            tmp_file.write(content)
            tmp_path = tmp_file.name

        file_type = ks_service.processor.get_file_type(file.filename)

        if package.source == "doc_summary":
            ingest = DocSummaryIngestService(db, current_user.id)
            document = await ingest.ingest_file(
                package_id=package_id,
                tmp_path=tmp_path,
                file_name=file.filename,
                file_type=file_type,
                file_size=len(content),
            )
        else:
            document = await ks_service.upload_document(
                file_name=file.filename,
                file_path=tmp_path,
                file_type=file_type,
                file_size=len(content),
                batch_id=package_id,
            )

        is_doc_summary = package.source == "doc_summary"
        schedule_module_activity(
            user=current_user,
            module="doc_summary" if is_doc_summary else "knowledge",
            redis_activity_type="doc_summary" if is_doc_summary else "knowledge_space",
            request=request,
            details={"package_id": package_id, "endpoint": "upload"},
            detail=f"upload package={package_id} file={file.filename}",
            usage_source="mindgraph",
            usage_action="knowledge_ingest",
            title=file.filename,
            prompt_preview=f"upload {file.filename}",
        )

        return _package_document_response(current_user.id, package_id, document, package_source=package.source)
    except DocSummaryContentTooLongError as e:
        raise HTTPException(
            status_code=413,
            detail=content_too_long_detail(char_count=e.char_count),
        ) from e
    except ValueError as e:
        if package.source in PERSONAL_KNOWLEDGE_SOURCES:
            logger.warning(
                "[PersonalKnowledge] upload rejected user=%s package=%s file=%r: %s",
                current_user.id,
                package_id,
                file.filename,
                e,
            )
        raise HTTPException(status_code=400, detail=str(e)) from e
    except DATABASE_ERRORS as e:
        if package.source in PERSONAL_KNOWLEDGE_SOURCES:
            logger.error(
                "[PersonalKnowledge] upload failed user=%s package=%s file=%r: %s",
                current_user.id,
                package_id,
                file.filename,
                e,
            )
        else:
            logger.error("[FileCenter] Upload to package %s failed: %s", package_id, e)
        raise HTTPException(status_code=500, detail="Upload failed") from e


@router.post("/packages/{package_id}/documents/ingest-text")
async def ingest_text(
    package_id: int,
    request: PackageIngestTextRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Ingest pasted text as a markdown source in a package."""
    package_service = KnowledgePackageService(db, current_user.id)
    package = await package_service.get_package(package_id)
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")
    try:
        title = request.title or (package.name if package.source == "doc_summary" else None) or "Pasted note"
        if package.source == "doc_summary":
            ingest = DocSummaryIngestService(db, current_user.id)
            document = await ingest.ingest_text(
                package_id,
                content=request.content,
                title=title,
                source_kind=request.source_kind or "paste",
                language=request.language,
            )
        else:
            document = await package_service.add_text_source(
                package_id,
                content=request.content,
                title=title,
                source_kind="paste",
                language=request.language,
            )
        is_doc_summary = package.source == "doc_summary"
        schedule_module_activity(
            user=current_user,
            module="doc_summary" if is_doc_summary else "knowledge",
            redis_activity_type="doc_summary" if is_doc_summary else "knowledge_space",
            request=http_request,
            details={"package_id": package_id, "endpoint": "ingest-text"},
            detail=f"ingest_text package={package_id}",
            usage_source="mindgraph",
            usage_action="knowledge_ingest",
            title=title,
            prompt_preview=title,
        )
        return _package_document_response(current_user.id, package_id, document, package_source=package.source)
    except DocSummaryContentTooLongError as e:
        raise HTTPException(
            status_code=413,
            detail=content_too_long_detail(char_count=e.char_count),
        ) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except DATABASE_ERRORS as e:
        logger.error("[FileCenter] Ingest text to package %s failed: %s", package_id, e)
        raise HTTPException(status_code=500, detail="Ingest failed") from e


@router.post("/packages/{package_id}/documents/ingest-web")
async def ingest_web(
    package_id: int,
    request: PackageIngestWebRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Ingest a web content snapshot (text + URL) as a source in a package."""
    package_service = KnowledgePackageService(db, current_user.id)
    package = await package_service.get_package(package_id)
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")
    try:
        if request.page_url:
            existing = await package_service.find_document_by_url(package_id, request.page_url)
            if existing:
                return _package_document_response(current_user.id, package_id, existing, package_source=package.source)

        title = request.page_title or request.page_url or "Web snapshot"
        if package.source == "doc_summary":
            ingest = DocSummaryIngestService(db, current_user.id)
            document = await ingest.ingest_text(
                package_id,
                content=request.page_content,
                title=title,
                source_kind="web",
                page_url=request.page_url,
                language=request.language,
            )
        else:
            document = await package_service.add_text_source(
                package_id,
                content=request.page_content,
                title=title,
                source_kind="web",
                page_url=request.page_url,
                language=request.language,
            )
        is_doc_summary = package.source == "doc_summary"
        schedule_module_activity(
            user=current_user,
            module="doc_summary" if is_doc_summary else "knowledge",
            redis_activity_type="doc_summary" if is_doc_summary else "knowledge_space",
            request=http_request,
            details={"package_id": package_id, "endpoint": "ingest-web"},
            detail=f"ingest_web package={package_id}",
            usage_source="mindgraph",
            usage_action="knowledge_ingest",
            title=title,
            prompt_preview=title,
        )
        return _package_document_response(current_user.id, package_id, document, package_source=package.source)
    except DocSummaryContentTooLongError as e:
        raise HTTPException(
            status_code=413,
            detail=content_too_long_detail(char_count=e.char_count),
        ) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except DATABASE_ERRORS as e:
        logger.error("[FileCenter] Ingest web to package %s failed: %s", package_id, e)
        raise HTTPException(status_code=500, detail="Ingest failed") from e


@router.post("/packages/{package_id}/documents/ingest-web-url")
async def ingest_web_url(
    package_id: int,
    request: PackageIngestWebUrlRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Fetch a public URL server-side and ingest as a web snapshot."""
    identifier = get_rate_limit_identifier(current_user, http_request)
    await check_endpoint_rate_limit(
        "doc_summary_ingest_web_url",
        identifier,
        max_requests=20,
        window_seconds=600,
    )
    service = KnowledgePackageService(db, current_user.id)
    package = await service.get_package(package_id)
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")
    page_url = request.page_url.strip()
    try:
        existing = await service.find_document_by_url(package_id, page_url)
        if existing:
            return _package_document_response(current_user.id, package_id, existing, package_source=package.source)

        page_content, page_title = await fetch_url_page_text(page_url)
        title = page_title or fallback_title_from_url(page_url)
        if package.source == "doc_summary":
            ingest = DocSummaryIngestService(db, current_user.id)
            document = await ingest.ingest_text(
                package_id,
                content=page_content,
                title=title,
                source_kind="web",
                page_url=page_url,
                language=request.language,
            )
        else:
            document = await service.add_text_source(
                package_id,
                content=page_content,
                title=title,
                source_kind="web",
                page_url=page_url,
                language=request.language,
            )
        is_doc_summary = package.source == "doc_summary"
        schedule_module_activity(
            user=current_user,
            module="doc_summary" if is_doc_summary else "knowledge",
            redis_activity_type="doc_summary" if is_doc_summary else "knowledge_space",
            request=http_request,
            details={"package_id": package_id, "endpoint": "ingest-web-url"},
            detail=f"ingest_web_url package={package_id}",
            usage_source="mindgraph",
            usage_action="knowledge_ingest",
            title=title,
            prompt_preview=page_url,
        )
        return _package_document_response(current_user.id, package_id, document, package_source=package.source)
    except DocSummaryContentTooLongError as e:
        raise HTTPException(
            status_code=413,
            detail=content_too_long_detail(char_count=e.char_count),
        ) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except DATABASE_ERRORS as e:
        logger.error("[FileCenter] Ingest web URL to package %s failed: %s", package_id, e)
        raise HTTPException(status_code=500, detail="Ingest failed") from e


@router.get("/packages/{package_id}/wiki")
async def get_package_wiki(
    package_id: int,
    slug: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """List the package's compiled wiki pages, and optionally read one (v2a)."""
    service = KnowledgePackageService(db, current_user.id)
    package = await service.get_package(package_id)
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")

    pages = package_wiki_store.list_pages(current_user.id, package_id)
    body = package_wiki_store.read_page(current_user.id, package_id, slug) if slug else None
    return guard_user_visible({"pages": pages, "slug": slug, "body": body})


@router.get("/audio-fetch/{token}")
async def fetch_hosted_audio(token: str):
    """Public, token-gated fetch so DashScope ASR can pull a hosted audio file.

    Intentionally unauthenticated: DashScope cannot send our session cookie. The
    token is a random, short-lived Redis key (see ``audio_hosting``) that maps to
    a specific on-disk path, so this cannot be used for path traversal — only
    explicitly published audio files are served.
    """
    file_path = await asyncio.to_thread(resolve_audio_path, token)
    if not file_path or not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(file_path, media_type="application/octet-stream")


@router.post("/packages/{package_id}/documents/start-processing")
async def start_package_processing(
    package_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Start indexing for pending or failed sources in a package."""
    package_service = KnowledgePackageService(db, current_user.id)
    package = await package_service.get_package(package_id)
    if not package:
        raise HTTPException(status_code=404, detail="Package not found")

    schedule_module_activity(
        user=current_user,
        module="knowledge",
        redis_activity_type="knowledge_space",
        request=request,
        details={"package_id": package_id, "endpoint": "start-processing"},
        detail=f"start_processing package={package_id}",
        usage_source="mindgraph",
        usage_action="knowledge_ingest",
        title=f"process_package_{package_id}",
        prompt_preview=f"start-processing package={package_id}",
    )

    documents = await package_service.get_package_documents(package_id)
    docs_to_process = [doc for doc in documents if doc.status in ("pending", "failed")]

    if not docs_to_process:
        if package.source in PERSONAL_KNOWLEDGE_SOURCES:
            logger.info(
                "[PersonalKnowledge] queue empty user=%s package=%s",
                current_user.id,
                package_id,
            )
        return {"message": "No pending documents to process", "processed_count": 0}

    processed_count = 0
    for doc in docs_to_process:
        try:
            _enqueue_processing(db, doc)
            await db.commit()
            process_document_task.delay(current_user.id, doc.id)
            if package.source in PERSONAL_KNOWLEDGE_SOURCES:
                logger.info(
                    "[PersonalKnowledge] queued user=%s package=%s document=%s file=%r status=queued",
                    current_user.id,
                    package_id,
                    doc.id,
                    doc.file_name,
                )
            processed_count += 1
        except DATABASE_ERRORS as exc:
            logger.error(
                "[FileCenter] Failed to start processing document %s in package %s: %s",
                doc.id,
                package_id,
                exc,
            )

    return {
        "message": f"Started processing {processed_count} document(s)",
        "processed_count": processed_count,
    }


@router.post("/packages/{package_id}/documents/reindex-sections")
async def reindex_package_sections(
    package_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Re-process completed sources so hierarchical section metadata is rebuilt."""
    package_service = KnowledgePackageService(db, current_user.id)
    try:
        result = await package_service.reindex_package_sections(package_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    enqueued_ids = result.get("enqueued_ids") or []
    for doc_id in enqueued_ids:
        process_document_task.delay(current_user.id, doc_id)

    return result


def _enqueue_processing(db: AsyncSession, document: KnowledgeDocument) -> None:
    """Mark a source as queued so the UI shows indexing progress."""
    document.status = "processing"
    document.processing_progress = "queued"
    document.processing_progress_percent = 0
    db.add(document)
