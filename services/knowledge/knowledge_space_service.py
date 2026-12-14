"""Knowledge Space Service.

Author: lycosa9527
Made by: MindSpring Team

Manages user knowledge spaces, document uploads, and processing.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import os
from pathlib import Path
from typing import List, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload, selectinload

from models.domain.knowledge_space import (
    DocumentVersion,
    KnowledgeDocument,
    KnowledgeSpace,
)
from services.knowledge.chunking_policy import resolve_chunking_policy
from services.knowledge.document_batch_service import stage_upload, upload_transaction
from services.knowledge.document_cleaner import get_document_cleaner
from services.knowledge.document_processing import extract_and_clean_text
from services.knowledge.document_processor import get_document_processor
from services.knowledge.document_cleanup import DocumentCleanup, lock_package
from services.knowledge.document_dispatch import personal_packages
from services.knowledge.document_quota import documents_toward_cap_stmt, ensure_space, over_quota_message
from services.knowledge.doc_summary_recovery import extract_heartbeat
from services.knowledge.package_rag_scope import PERSONAL_KNOWLEDGE_SOURCES
from services.knowledge.personal_knowledge_log import log_personal_knowledge
from services.utils.safe_upload import safe_upload_basename
from services.knowledge.personal_knowledge_publish import publish_personal_knowledge
from services.utils.error_types import DATABASE_ERRORS
from services.knowledge.document_versioning import get_document_versions as get_document_versions_helper
from services.knowledge.document_versioning import rollback_document as rollback_document_helper
from services.knowledge.document_versioning import stage_revision

logger = logging.getLogger(__name__)

# Three folders, ten sources each. The per-user cap is the product of those two.
MAX_DOCUMENTS_PER_PACKAGE = 10
MAX_DOCUMENTS_PER_USER_DEFAULT = MAX_DOCUMENTS_PER_PACKAGE * 3


class KnowledgeSpaceService:
    """
    Knowledge space management service.

    Handles document uploads, processing, and deletion with user isolation.
    """

    def __init__(self, db: AsyncSession, user_id: int):
        """
        Initialize service for specific user.

        Args:
            db: Async database session
            user_id: User ID (all operations scoped to this user)
        """
        self.db = db
        self.user_id = user_id
        self.processor = get_document_processor()
        self.cleaner = get_document_cleaner()

        # Configuration
        self.max_documents = int(os.getenv("MAX_DOCUMENTS_PER_USER", str(MAX_DOCUMENTS_PER_USER_DEFAULT)))
        self.max_file_size = int(os.getenv("MAX_FILE_SIZE", "52428800"))  # 50MB
        self.storage_dir = Path(os.getenv("KNOWLEDGE_STORAGE_DIR", "./storage/knowledge_documents"))
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    async def reserve_upload(self, package_id: int) -> int:
        """Serialize quota checks through insert, including concurrent first uploads."""
        space = await ensure_space(self.db, self.user_id)
        await self.db.scalar(select(KnowledgeSpace.id).where(KnowledgeSpace.id == space.id).with_for_update())
        package = await lock_package(self.db, self.user_id, package_id)
        if not package.name or package.source not in PERSONAL_KNOWLEDGE_SOURCES:
            raise ValueError("A personal knowledge folder is required")
        count = await self.db.scalar(documents_toward_cap_stmt(space.id))
        if count is not None and count >= self.max_documents:
            raise ValueError(over_quota_message(self.max_documents, count))
        folder_count = await self.db.scalar(
            select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.batch_id == package_id)
        )
        if folder_count is not None and folder_count >= MAX_DOCUMENTS_PER_PACKAGE:
            raise ValueError(
                f"Maximum {MAX_DOCUMENTS_PER_PACKAGE} documents allowed in a folder. Please delete a source first."
            )
        return space.id

    async def rollback_document(self, document_id: int, version_number: int) -> KnowledgeDocument:
        """
        Rollback document to a previous version.

        Args:
            document_id: Document ID
            version_number: Version number to rollback to

        Returns:
            Rolled back KnowledgeDocument instance
        """
        return await rollback_document_helper(
            self.db,
            self.user_id,
            document_id,
            version_number,
            self.storage_dir,
            self.process_document,
        )

    async def get_document_versions(self, document_id: int) -> List[DocumentVersion]:
        """
        Get all versions for a document.

        Args:
            document_id: Document ID

        Returns:
            List of DocumentVersion instances
        """
        return await get_document_versions_helper(self.db, self.user_id, document_id)

    async def upload_document(
        self,
        file_name: str,
        file_path: str,
        file_type: str,
        file_size: int,
        batch_id: int,
    ) -> KnowledgeDocument:
        """
        Upload document (creates record, actual processing happens in background).

        Args:
            file_name: Original filename
            file_path: Temporary file path
            file_type: MIME type
            file_size: File size in bytes
            batch_id: Personal File Center package to attach the source to

        Returns:
            KnowledgeDocument instance
        """
        file_name = safe_upload_basename(file_name)
        if file_size > self.max_file_size:
            raise ValueError(f"File size ({file_size} bytes) exceeds maximum ({self.max_file_size} bytes)")

        if not self.processor.is_supported(file_type):
            raise ValueError(f"Unsupported file type: {file_type}")

        space_id = await self.reserve_upload(batch_id)
        existing = await self.db.scalar(
            select(KnowledgeDocument.id).where(
                KnowledgeDocument.space_id == space_id,
                KnowledgeDocument.file_name == file_name,
            )
        )

        if existing:
            raise ValueError(f"Document with name '{file_name}' already exists")

        user_dir = self.storage_dir / str(self.user_id)
        document = KnowledgeDocument(
            space_id=space_id,
            file_name=file_name,
            file_type=file_type,
            file_size=file_size,
            status="pending",
            batch_id=batch_id,
        )
        async with upload_transaction(self.db, user_dir) as staged:
            await stage_upload(document, Path(file_path), user_dir, staged)
            self.db.add(document)

        log_personal_knowledge("upload", user=self.user_id, package=batch_id, document=document.id, file=file_name)
        return document

    async def process_document(self, document_id: int, claim: str, attempt: str) -> bool:
        """Consume a queued claim at most once and release the transaction before file I/O."""
        document = await self.db.scalar(
            select(KnowledgeDocument)
            .join(KnowledgeSpace)
            .where(
                KnowledgeDocument.id == document_id,
                KnowledgeSpace.user_id == self.user_id,
                KnowledgeDocument.batch_id.in_(personal_packages(self.user_id)),
                KnowledgeDocument.status == "processing",
                KnowledgeDocument.processing_task_id == claim,
                KnowledgeDocument.processing_progress.in_(("queued", "rollback", "updating")),
                KnowledgeDocument.file_path != "",
            )
            .options(lazyload("*"), selectinload(KnowledgeDocument.space).lazyload("*"))
            .with_for_update(of=KnowledgeDocument)
            .execution_options(populate_existing=True)
        )
        if document is None:
            await self.db.rollback()
            return False
        rules = document.space.processing_rules
        metadata = dict(document.doc_metadata or {})
        policy = resolve_chunking_policy(document.file_type, rules, ingest_source=metadata.get("ingest_source"))
        document.doc_metadata = {**metadata, "chunking_engine": policy.engine, "chunking_mode": policy.mode}
        document.processing_task_id = attempt
        document.processing_progress = "extracting"
        document.processing_progress_percent = 10
        await self.db.commit()
        log_personal_knowledge(
            "extracting", user=self.user_id, package=document.batch_id, document=document_id, file=document.file_name
        )
        async with extract_heartbeat(self.user_id, document_id, attempt=attempt):
            cleaned, pages, headings = await extract_and_clean_text(self.processor, self.cleaner, document, rules)
            if not await publish_personal_knowledge(self.db, self.user_id, document, cleaned, headings, pages):
                raise ValueError("Only a personal knowledge folder is indexed")
        return True

    async def delete_document(self, document_id: int) -> None:
        """Commit the owner-scoped deletion before retiring files or cached text."""
        try:
            document = await self.db.scalar(
                select(KnowledgeDocument)
                .join(KnowledgeSpace)
                .where(KnowledgeDocument.id == document_id, KnowledgeSpace.user_id == self.user_id)
                .with_for_update(of=KnowledgeDocument)
                .execution_options(populate_existing=True)
            )
            if not document:
                raise ValueError(f"Document {document_id} not found or access denied")
            cleanup = await DocumentCleanup.stage(self.db, document)
            await self.db.commit()
        except DATABASE_ERRORS:
            await self.db.rollback()
            raise

        await cleanup.retire(self.user_id)
        logger.info("[KnowledgeSpace] Deleted document %s for user %s", document_id, self.user_id)

    async def get_user_documents(self) -> List[KnowledgeDocument]:
        """Get all documents for user."""
        result = await self.db.execute(
            select(KnowledgeDocument)
            .join(KnowledgeSpace)
            .where(KnowledgeSpace.user_id == self.user_id)
            .order_by(KnowledgeDocument.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_document(self, document_id: int) -> Optional[KnowledgeDocument]:
        """
        Get document by ID (with ownership check).

        Args:
            document_id: Document ID

        Returns:
            KnowledgeDocument or None
        """
        result = await self.db.execute(
            select(KnowledgeDocument)
            .join(KnowledgeSpace)
            .where(
                and_(
                    KnowledgeDocument.id == document_id,
                    KnowledgeSpace.user_id == self.user_id,
                )
            )
        )
        return result.scalars().first()

    async def update_document(
        self, document_id: int, file_path: str, file_name: Optional[str] = None
    ) -> KnowledgeDocument:
        """Stage a replacement without overwriting the original, then publish it."""
        result = await self.db.execute(
            select(KnowledgeDocument)
            .join(KnowledgeSpace)
            .where(
                KnowledgeDocument.id == document_id,
                KnowledgeSpace.user_id == self.user_id,
                KnowledgeDocument.batch_id.in_(personal_packages(self.user_id)),
            )
            .with_for_update(of=KnowledgeDocument)
            .execution_options(populate_existing=True)
        )
        document = result.scalars().first()

        if not document:
            raise ValueError(f"Document {document_id} not found or access denied")

        file_size = Path(file_path).stat().st_size
        if file_size > self.max_file_size:
            raise ValueError(f"File size ({file_size} bytes) exceeds maximum ({self.max_file_size} bytes)")

        name = safe_upload_basename(file_name or document.file_name)
        file_type = self.processor.get_file_type(name)
        if not self.processor.is_supported(file_type):
            raise ValueError(f"Unsupported file type: {file_type}")
        await stage_revision(
            self.db,
            self.user_id,
            document,
            self.storage_dir,
            Path(file_path),
            self.process_document,
            name=name,
            file_type=file_type,
        )
        return document
