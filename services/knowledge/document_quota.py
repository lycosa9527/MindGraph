"""Which stored files consume the per-user document cap.

Only named personal folders share the pool. Unattached legacy files and
Document Summary extracts cannot consume a personal slot.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from models.domain.knowledge_space import DocumentBatch, KnowledgeDocument, KnowledgeSpace
from services.knowledge.package_rag_scope import PERSONAL_KNOWLEDGE_SOURCES


async def ensure_space(db: AsyncSession, user_id: int) -> KnowledgeSpace:
    """Resolve simultaneous first uploads without racing the unique user constraint."""
    lookup = select(KnowledgeSpace).where(KnowledgeSpace.user_id == user_id).options(lazyload(KnowledgeSpace.documents))
    space = await db.scalar(lookup)
    if space is None:
        await db.execute(
            insert(KnowledgeSpace).values(user_id=user_id).on_conflict_do_nothing(index_elements=["user_id"])
        )
        space = (await db.execute(lookup)).scalar_one()
    return space


def documents_toward_cap_stmt(space_id: int) -> Select[int]:
    """Count files that still belong to a folder other than Document Summary.

    An inner join drops a file whose folder row is gone. Those rows are
    invisible in settings, so they must not fill the library.
    """
    return (
        select(func.count(KnowledgeDocument.id))
        .select_from(KnowledgeDocument)
        .join(DocumentBatch, KnowledgeDocument.batch_id == DocumentBatch.id)
        .where(
            KnowledgeDocument.space_id == space_id,
            DocumentBatch.name.is_not(None),
            DocumentBatch.source.in_(PERSONAL_KNOWLEDGE_SOURCES),
        )
    )


def over_quota_message(max_documents: int, count: int) -> str:
    """Rejection text. The stored count is included so an empty folder is explainable."""
    return f"Maximum {max_documents} documents allowed ({count} already stored). Please delete a document first."
