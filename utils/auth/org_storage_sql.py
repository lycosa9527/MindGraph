"""
PostgreSQL byte sums for organization resource-space estimates.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Callable

from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from models.domain.auth import User
from models.domain.diagram_snapshots import DiagramSnapshot
from models.domain.diagrams import Diagram
from models.domain.knowledge_space import (
    ChunkAttachment,
    DocumentChunk,
    KnowledgeDocument,
    KnowledgeSpace,
)
from models.domain.library_course_resources import LibraryCourseResource
from models.domain.mindmate_export_job import MindmateExportJob
from models.domain.mindmate_seminar import MindmateSeminarBackgroundFile, MindmateSeminarSession
from models.domain.school_zone import SharedDiagram
from models.domain.training import TrainingCourse, TrainingCourseAsset
from models.domain.workshop_chat import FileAttachment

ColumnBytesFn = Callable[[Any], ColumnElement[Any]]

SQL_FIELDS = (
    "diagrams_bytes",
    "snapshots_bytes",
    "shared_diagrams_bytes",
    "knowledge_bytes",
    "knowledge_attachments_bytes",
    "knowledge_markdown_fallback_bytes",
    "seminar_bytes",
    "seminar_text_bytes",
    "workshop_bytes",
    "workshop_text_bytes",
    "training_bytes",
    "course_resource_db_bytes",
    "knowledge_chunk_bytes",
    "showcase_spec_bytes",
    "learning_spec_bytes",
    "preview_spec_bytes",
    "library_demo_bytes",
    "zhihui_text_bytes",
    "classroom_text_bytes",
    "kitty_text_bytes",
    "comment_text_bytes",
    "vod_text_bytes",
    "export_bytes",
)


def pg_column_bytes(column: Any) -> ColumnElement[Any]:
    """Stored byte size for a PostgreSQL column value (0 when NULL)."""
    return func.coalesce(func.pg_column_size(column), 0)


def text_fallback_bytes(column: Any) -> ColumnElement[Any]:
    """Fallback payload size when pg_column_size is unavailable (e.g. SQLite tests)."""
    return func.coalesce(func.octet_length(cast(column, Text)), 0)


def column_bytes_fn(dialect_name: str) -> ColumnBytesFn:
    """Pick pg_column_size on PostgreSQL, otherwise a text-length fallback."""
    if dialect_name == "postgresql":
        return pg_column_bytes
    return text_fallback_bytes


def as_org_map(rows: list[Any]) -> dict[int, int]:
    """Convert grouped (org_id, bytes) rows into a map."""
    mapping: dict[int, int] = {}
    for org_id, total in rows:
        if org_id is None:
            continue
        mapping[int(org_id)] = int(total or 0)
    return mapping


def add_maps(target: dict[int, int], extra: dict[int, int]) -> None:
    """Add one org-byte map into another."""
    for org_id, total in extra.items():
        target[org_id] = target.get(org_id, 0) + total


async def run_grouped(db: AsyncSession, stmt: Any) -> dict[int, int]:
    """Execute a grouped (org_id, bytes) query."""
    return as_org_map(list((await db.execute(stmt)).all()))


def _doc_summary_lite_flag() -> ColumnElement[Any]:
    """True when a knowledge document stores converted markdown only."""
    return KnowledgeDocument.doc_metadata.contains({"doc_summary_lite": True})


def seminar_org_expr() -> ColumnElement[Any]:
    """School for a seminar: session org, otherwise the host's org."""
    return func.coalesce(MindmateSeminarSession.organization_id, User.organization_id)


def user_org_sum(column: Any, col_bytes: ColumnBytesFn) -> Any:
    """Grouped user-owned column size."""
    return (
        select(User.organization_id, func.coalesce(func.sum(col_bytes(column)), 0))
        .where(User.organization_id.isnot(None))
        .group_by(User.organization_id)
    )


async def grouped_diagram_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum diagram spec and thumbnail bytes by organization."""
    stmt = (
        select(
            User.organization_id,
            func.coalesce(func.sum(col_bytes(Diagram.spec) + col_bytes(Diagram.thumbnail)), 0),
        )
        .select_from(Diagram)
        .join(User, Diagram.user_id == User.id)
        .where(User.organization_id.isnot(None), Diagram.is_deleted.is_(False))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_snapshot_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum snapshot spec bytes by organization."""
    stmt = (
        select(User.organization_id, func.coalesce(func.sum(col_bytes(DiagramSnapshot.spec)), 0))
        .select_from(DiagramSnapshot)
        .join(User, DiagramSnapshot.user_id == User.id)
        .where(User.organization_id.isnot(None))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_shared_diagram_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum shared-diagram payload bytes by organization."""
    stmt = (
        select(
            SharedDiagram.organization_id,
            func.coalesce(
                func.sum(col_bytes(SharedDiagram.diagram_data) + col_bytes(SharedDiagram.thumbnail)),
                0,
            ),
        )
        .where(SharedDiagram.is_active.is_(True))
        .group_by(SharedDiagram.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(SharedDiagram.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_knowledge_bytes(db: AsyncSession, org_id: int | None) -> dict[int, int]:
    """Sum retained knowledge-document sizes by organization."""
    stmt = (
        select(User.organization_id, func.coalesce(func.sum(KnowledgeDocument.file_size), 0))
        .select_from(KnowledgeDocument)
        .join(KnowledgeSpace, KnowledgeDocument.space_id == KnowledgeSpace.id)
        .join(User, KnowledgeSpace.user_id == User.id)
        .where(
            User.organization_id.isnot(None),
            or_(KnowledgeDocument.doc_metadata.is_(None), ~_doc_summary_lite_flag()),
        )
        .group_by(User.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_knowledge_markdown_fallback_bytes(
    db: AsyncSession,
    org_id: int | None,
) -> dict[int, int]:
    """Estimate converted-markdown bytes when COS listing is unavailable."""
    extract_chars = KnowledgeDocument.doc_metadata["extract_char_count"].as_integer()
    markdown_bytes = func.coalesce(extract_chars, KnowledgeDocument.file_size)
    stmt = (
        select(User.organization_id, func.coalesce(func.sum(markdown_bytes), 0))
        .select_from(KnowledgeDocument)
        .join(KnowledgeSpace, KnowledgeDocument.space_id == KnowledgeSpace.id)
        .join(User, KnowledgeSpace.user_id == User.id)
        .where(User.organization_id.isnot(None), _doc_summary_lite_flag())
        .group_by(User.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_knowledge_attachment_bytes(db: AsyncSession, org_id: int | None) -> dict[int, int]:
    """Sum knowledge chunk attachment sizes by organization."""
    stmt = (
        select(User.organization_id, func.coalesce(func.sum(ChunkAttachment.file_size), 0))
        .select_from(ChunkAttachment)
        .join(DocumentChunk, ChunkAttachment.chunk_id == DocumentChunk.id)
        .join(KnowledgeDocument, DocumentChunk.document_id == KnowledgeDocument.id)
        .join(KnowledgeSpace, KnowledgeDocument.space_id == KnowledgeSpace.id)
        .join(User, KnowledgeSpace.user_id == User.id)
        .where(User.organization_id.isnot(None))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_seminar_bytes(db: AsyncSession, org_id: int | None) -> dict[int, int]:
    """Sum seminar file and audio sizes by organization."""
    org_expr = seminar_org_expr()
    stmt = (
        select(org_expr, func.coalesce(func.sum(MindmateSeminarBackgroundFile.size_bytes), 0))
        .select_from(MindmateSeminarBackgroundFile)
        .join(MindmateSeminarSession, MindmateSeminarBackgroundFile.session_id == MindmateSeminarSession.id)
        .join(User, MindmateSeminarSession.owner_user_id == User.id)
        .where(org_expr.isnot(None))
        .group_by(org_expr)
    )
    if org_id is not None:
        stmt = stmt.where(org_expr == org_id)
    return await run_grouped(db, stmt)


async def grouped_workshop_bytes(db: AsyncSession, org_id: int | None) -> dict[int, int]:
    """Sum workshop attachment sizes by uploader organization."""
    stmt = (
        select(User.organization_id, func.coalesce(func.sum(FileAttachment.file_size), 0))
        .select_from(FileAttachment)
        .join(User, FileAttachment.uploader_id == User.id)
        .where(User.organization_id.isnot(None))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_training_bytes(db: AsyncSession, org_id: int | None) -> dict[int, int]:
    """Sum school-owned training course asset sizes by organization."""
    stmt = (
        select(User.organization_id, func.coalesce(func.sum(TrainingCourseAsset.bytes_size), 0))
        .select_from(TrainingCourseAsset)
        .join(TrainingCourse, TrainingCourseAsset.course_id == TrainingCourse.id)
        .join(User, TrainingCourse.owner_id == User.id)
        .where(User.organization_id.isnot(None), TrainingCourse.is_system.is_(False))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_course_resource_bytes(db: AsyncSession, org_id: int | None) -> dict[int, int]:
    """Sum unpacked 互动网页 sizes by the owner's organization."""
    stmt = (
        select(User.organization_id, func.coalesce(func.sum(LibraryCourseResource.byte_size), 0))
        .select_from(LibraryCourseResource)
        .join(User, LibraryCourseResource.user_id == User.id)
        .where(User.organization_id.isnot(None))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_export_bytes(db: AsyncSession, org_id: int | None) -> dict[int, int]:
    """Sum MindMate export artifact sizes by organization."""
    org_expr = func.coalesce(MindmateExportJob.organization_id, User.organization_id)
    stmt = (
        select(org_expr, func.coalesce(func.sum(MindmateExportJob.artifact_size_bytes), 0))
        .select_from(MindmateExportJob)
        .outerjoin(User, MindmateExportJob.created_by_user_id == User.id)
        .where(org_expr.isnot(None), MindmateExportJob.artifact_size_bytes.isnot(None))
        .group_by(org_expr)
    )
    if org_id is not None:
        stmt = stmt.where(org_expr == org_id)
    return await run_grouped(db, stmt)
