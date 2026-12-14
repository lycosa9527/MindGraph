"""Extract and clean text for personal knowledge publishing.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from models.domain.knowledge_space import KnowledgeDocument
from services.knowledge.document_structure import (
    StructureHeading,
    extract_docx_headings,
    extract_document_structure,
)

logger = logging.getLogger(__name__)
_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _extract(processor, file_path: str, file_type: str, clean: Callable[[str], str]):
    """Read the file in a worker thread, never passing a session or ORM row."""
    headings: list[StructureHeading] = []
    pages = None
    if file_type == "application/pdf":
        text, pages = processor.extract_text_with_pages(file_path, file_type)
        headings = extract_document_structure(file_path, file_type)
    elif file_type == _DOCX:
        text, headings = extract_docx_headings(file_path, clean_block=clean)
    else:
        text = processor.extract_text(file_path, file_type)
    if isinstance(text, list):
        text = "\n".join(str(item) for item in text)
    if not isinstance(text, str):
        text = str(text) if text else ""
    language = processor.detect_language(text)
    metadata = processor.extract_metadata(file_path, file_type)
    cleaned = text if file_type == _DOCX else clean(text)
    return cleaned, pages, headings, language, metadata


async def extract_and_clean_text(
    processor,
    cleaner,
    document: KnowledgeDocument,
    processing_rules: dict | None,
) -> tuple[str, list[dict[str, Any]] | None, list[StructureHeading]]:
    """Stage extracted attributes for the caller's next progress commit."""
    document_id = document.id

    def clean(text: str) -> str:
        try:
            if processing_rules and "rules" in processing_rules:
                return cleaner.clean_with_rules(text, processing_rules.get("rules"))
            return cleaner.clean(text, remove_extra_spaces=True, remove_urls_emails=False)
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            logger.error("[KnowledgeSpace] Text cleaning failed for document %s: %s", document_id, exc)
            raise ValueError(f"文本清理失败: {exc}") from exc

    cleaned, pages, headings, language, metadata = await asyncio.to_thread(
        _extract, processor, document.file_path, document.file_type, clean
    )

    if language:
        document.language = language
    if metadata:
        # Reassign JSONB so SQLAlchemy tracks changes to an existing mapping.
        document.doc_metadata = {**(document.doc_metadata or {}), **metadata}
    return cleaned, pages, headings
