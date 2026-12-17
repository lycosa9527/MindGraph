"""
Knowledge Space Documents Router
=================================

Document CRUD operations and processing endpoints.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import tempfile

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.functions import count as sa_count

from config.database import get_async_db
from models.domain.auth import User
from models.domain.knowledge_space import DocumentBatch, DocumentChunk, KnowledgeDocument
from models.requests.requests_knowledge_space import ProcessSelectedRequest
from models.responses import BatchResponse, DocumentListResponse, DocumentResponse
from services.knowledge.document_dispatch import dispatch_documents
from services.knowledge.knowledge_space_service import KnowledgeSpaceService
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from tasks.knowledge_space_tasks import process_document_task
from utils.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/documents/upload", deprecated=True, dependencies=[Depends(get_current_user)])
@router.post("/documents/batch-upload", deprecated=True, dependencies=[Depends(get_current_user)])
async def retired_folderless_upload() -> None:
    """Folderless files cannot be published by the personal knowledge indexer."""
    raise HTTPException(
        status_code=410,
        detail="Upload each file to /api/knowledge-space/packages/{package_id}/documents/upload, "
        "then POST /api/knowledge-space/packages/{package_id}/documents/start-processing.",
    )


@router.get("/batches/{batch_id}")
async def get_batch_status(
    batch_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Get batch processing status.

    Requires authentication. Verifies ownership.
    """
    # The legacy parent task's incremental counters do not reflect retries or deletions.
    result = await db.execute(
        select(
            DocumentBatch.id,
            DocumentBatch.created_at,
            DocumentBatch.updated_at,
            func.max(KnowledgeDocument.updated_at).label("last_change"),
            func.count(KnowledgeDocument.id).label("total"),
            func.count().filter(KnowledgeDocument.status == "completed").label("completed"),
            func.count().filter(KnowledgeDocument.status == "failed").label("failed"),
            func.count().filter(KnowledgeDocument.status == "processing").label("active"),
        )
        .outerjoin(KnowledgeDocument, KnowledgeDocument.batch_id == DocumentBatch.id)
        .where(DocumentBatch.id == batch_id, DocumentBatch.user_id == current_user.id)
        .group_by(DocumentBatch.id)
    )
    batch = result.one_or_none()

    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    status = "processing" if batch.active else "pending"
    if batch.total and batch.completed + batch.failed == batch.total:
        status = "completed" if batch.completed else "failed"
    return BatchResponse(
        batch_id=batch.id,
        status=status,
        total_count=batch.total,
        completed_count=batch.completed,
        failed_count=batch.failed,
        created_at=batch.created_at.isoformat(),
        updated_at=max(batch.last_change or batch.updated_at, batch.updated_at).isoformat(),
    )


@router.get("/documents")
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    List all documents in user's knowledge space.

    Requires authentication. Automatically filters by user.
    """
    service = KnowledgeSpaceService(db, current_user.id)
    documents = await service.get_user_documents()

    return DocumentListResponse(
        documents=[
            DocumentResponse(
                id=doc.id,
                file_name=doc.file_name,
                file_type=doc.file_type,
                file_size=doc.file_size,
                status=doc.status,
                chunk_count=doc.chunk_count,
                error_message=doc.error_message,
                processing_progress=doc.processing_progress,
                processing_progress_percent=doc.processing_progress_percent or 0,
                created_at=doc.created_at.isoformat(),
                updated_at=doc.updated_at.isoformat(),
            )
            for doc in documents
        ],
        total=len(documents),
    )


@router.get("/documents/{document_id}")
async def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Get document details.

    Requires authentication. Verifies ownership.
    """
    service = KnowledgeSpaceService(db, current_user.id)
    document = await service.get_document(document_id)

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    return DocumentResponse(
        id=document.id,
        file_name=document.file_name,
        file_type=document.file_type,
        file_size=document.file_size,
        status=document.status,
        chunk_count=document.chunk_count,
        error_message=document.error_message,
        created_at=document.created_at.isoformat(),
        updated_at=document.updated_at.isoformat(),
    )


@router.put("/documents/{document_id}")
async def update_document(
    document_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Update a document with new file content.

    Changed files are republished before returning.
    Requires authentication. Verifies ownership.
    """
    service = KnowledgeSpaceService(db, current_user.id)

    try:
        # Save uploaded file temporarily
        with tempfile.NamedTemporaryFile() as tmp_file:
            content = await file.read()
            tmp_file.write(content)
            tmp_file.flush()
            document = await service.update_document(
                document_id=document_id, file_path=tmp_file.name, file_name=file.filename
            )

        return DocumentResponse(
            id=document.id,
            file_name=document.file_name,
            file_type=document.file_type,
            file_size=document.file_size,
            status=document.status,
            chunk_count=document.chunk_count,
            error_message=document.error_message,
            processing_progress=document.processing_progress,
            processing_progress_percent=document.processing_progress_percent or 0,
            created_at=document.created_at.isoformat(),
            updated_at=document.updated_at.isoformat(),
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except BACKGROUND_INFRA_ERRORS as e:
        logger.error(
            "[KnowledgeSpaceAPI] Update failed for user %s, document %s: %s",
            current_user.id,
            document_id,
            e,
        )
        raise HTTPException(status_code=500, detail="Update failed") from e


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Delete a document and all associated data.

    Requires authentication. Verifies ownership.
    """
    service = KnowledgeSpaceService(db, current_user.id)

    try:
        await service.delete_document(document_id)
        return {"message": "Document deleted successfully"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except BACKGROUND_INFRA_ERRORS as e:
        logger.error(
            "[KnowledgeSpaceAPI] Delete failed for user %s, document %s: %s",
            current_user.id,
            document_id,
            e,
        )
        raise HTTPException(status_code=500, detail="Delete failed") from e


@router.get("/documents/{document_id}/status")
async def get_document_status(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Get document processing status.

    Requires authentication. Verifies ownership.
    """
    service = KnowledgeSpaceService(db, current_user.id)
    document = await service.get_document(document_id)

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    return {
        "status": document.status,
        "chunk_count": document.chunk_count,
        "error_message": document.error_message,
        "processing_task_id": document.processing_task_id,
        "processing_progress": document.processing_progress,
        "processing_progress_percent": document.processing_progress_percent,
    }


@router.get("/documents/{document_id}/chunks")
async def get_document_chunks(
    document_id: int,
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Get chunks for a document with pagination.

    Requires authentication. Verifies ownership.
    """
    service = KnowledgeSpaceService(db, current_user.id)
    document = await service.get_document(document_id)

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    offset_val = (page - 1) * page_size
    result = await db.execute(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index)
        .offset(offset_val)
        .limit(page_size)
    )
    chunks = result.scalars().all()

    count_result = await db.execute(
        select(sa_count()).select_from(DocumentChunk).where(DocumentChunk.document_id == document_id)
    )
    total = count_result.scalar_one()

    return {
        "document_id": document_id,
        "file_name": document.file_name,
        "total": total,
        "page": page,
        "page_size": page_size,
        "chunks": [
            {
                "id": chunk.id,
                "chunk_index": chunk.chunk_index,
                "text": chunk.text,
                "start_char": chunk.start_char,
                "end_char": chunk.end_char,
                "metadata": {},
            }
            for chunk in chunks
        ],
    }


@router.post("/documents/start-processing")
async def start_processing(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Manually trigger processing for all pending documents in user's knowledge space.

    Requires authentication. Processes all documents with status 'pending' or 'failed'.
    """
    service = KnowledgeSpaceService(db, current_user.id)
    documents = await service.get_user_documents()

    pending_docs = [doc for doc in documents if doc.status in ("pending", "failed")]

    if not pending_docs:
        return {"message": "No pending documents to process", "processed_count": 0}

    accepted = await dispatch_documents(
        db, current_user.id, [doc.id for doc in pending_docs], process_document_task.delay
    )
    processed_count = len(accepted)

    return {
        "message": f"Started processing {processed_count} document(s)",
        "processed_count": processed_count,
    }


@router.post("/documents/process-selected")
async def process_selected_documents(
    request: ProcessSelectedRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Process selected documents by their IDs.

    Requires authentication. Verifies ownership. Only processes documents with
    status 'pending' or 'failed'.
    """
    service = KnowledgeSpaceService(db, current_user.id)
    documents = await service.get_user_documents()

    # Filter to only user's documents that are pending/failed and in the selected list
    user_doc_ids = {doc.id for doc in documents}
    valid_ids = [doc_id for doc_id in request.document_ids if doc_id in user_doc_ids]

    if not valid_ids:
        raise HTTPException(status_code=400, detail="No valid documents to process")

    # Get documents that can be processed (pending or failed status)
    docs_to_process = [doc for doc in documents if doc.id in valid_ids and doc.status in ("pending", "failed")]

    if not docs_to_process:
        return {"message": "No pending documents in selection", "processed_count": 0}

    accepted = await dispatch_documents(
        db, current_user.id, [doc.id for doc in docs_to_process], process_document_task.delay
    )
    processed_count = len(accepted)

    return {
        "message": f"Started processing {processed_count} document(s)",
        "processed_count": processed_count,
    }
