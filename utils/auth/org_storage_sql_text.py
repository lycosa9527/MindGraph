"""
PostgreSQL text and JSON byte sums for organization resource-space estimates.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.generation_preview_link import GenerationPreviewLink
from models.domain.kitty_one_sentence import KittyOneSentenceTurn
from models.domain.knowledge_space import (
    ChildChunk,
    DocumentChunk,
    KnowledgeDocument,
    KnowledgeSpace,
)
from models.domain.learning_space import (
    LearningAssignment,
    LearningSheetCapture,
    LearningSheetToken,
    LearningSubmission,
)
from models.domain.library import LibraryDanmaku, LibraryDanmakuReply
from models.domain.library_demo import UserLibraryDemo
from models.domain.mind_classroom import MindClassroomJob, MindClassroomSlide
from models.domain.mindmate_seminar import (
    MindmateSeminarHighlight,
    MindmateSeminarMessage,
    MindmateSeminarMinutesDraft,
    MindmateSeminarSession,
)
from models.domain.school_zone import SharedDiagram, SharedDiagramComment
from models.domain.showcase import ShowcasePost
from models.domain.vod import VodMedia
from models.domain.workshop_chat import ChatChannel, ChatMessage, DirectMessage
from models.domain.zhihui import ZhihuiConversation, ZhihuiGeneration
from utils.auth.org_storage_sql import (
    ColumnBytesFn,
    add_maps,
    run_grouped,
    seminar_org_expr,
    user_org_sum,
)


async def grouped_seminar_text_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum seminar chat, highlight, and minutes text by organization."""
    org_expr = seminar_org_expr()
    totals: dict[int, int] = {}
    queries = (
        select(org_expr, func.coalesce(func.sum(col_bytes(MindmateSeminarMessage.content)), 0))
        .select_from(MindmateSeminarMessage)
        .join(MindmateSeminarSession, MindmateSeminarMessage.session_id == MindmateSeminarSession.id)
        .join(User, MindmateSeminarSession.owner_user_id == User.id),
        select(org_expr, func.coalesce(func.sum(col_bytes(MindmateSeminarHighlight.text)), 0))
        .select_from(MindmateSeminarHighlight)
        .join(MindmateSeminarSession, MindmateSeminarHighlight.session_id == MindmateSeminarSession.id)
        .join(User, MindmateSeminarSession.owner_user_id == User.id),
        select(org_expr, func.coalesce(func.sum(col_bytes(MindmateSeminarMinutesDraft.body)), 0))
        .select_from(MindmateSeminarMinutesDraft)
        .join(MindmateSeminarSession, MindmateSeminarMinutesDraft.session_id == MindmateSeminarSession.id)
        .join(User, MindmateSeminarSession.owner_user_id == User.id),
        select(org_expr, func.coalesce(func.sum(col_bytes(MindmateSeminarSession.brief_goals)), 0))
        .select_from(MindmateSeminarSession)
        .join(User, MindmateSeminarSession.owner_user_id == User.id),
    )
    for stmt in queries:
        stmt = stmt.where(org_expr.isnot(None)).group_by(org_expr)
        if org_id is not None:
            stmt = stmt.where(org_expr == org_id)
        add_maps(totals, await run_grouped(db, stmt))
    return totals


async def grouped_workshop_text_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum workshop channel and direct-message text by organization."""
    totals: dict[int, int] = {}
    channel_stmt = (
        select(ChatChannel.organization_id, func.coalesce(func.sum(col_bytes(ChatMessage.content)), 0))
        .select_from(ChatMessage)
        .join(ChatChannel, ChatMessage.channel_id == ChatChannel.id)
        .where(ChatChannel.organization_id.isnot(None), ChatMessage.is_deleted.is_(False))
        .group_by(ChatChannel.organization_id)
    )
    dm_stmt = (
        select(User.organization_id, func.coalesce(func.sum(col_bytes(DirectMessage.content)), 0))
        .select_from(DirectMessage)
        .join(User, DirectMessage.sender_id == User.id)
        .where(User.organization_id.isnot(None), DirectMessage.is_deleted.is_(False))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        channel_stmt = channel_stmt.where(ChatChannel.organization_id == org_id)
        dm_stmt = dm_stmt.where(User.organization_id == org_id)
    add_maps(totals, await run_grouped(db, channel_stmt))
    add_maps(totals, await run_grouped(db, dm_stmt))
    return totals


async def grouped_knowledge_chunk_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum stored knowledge chunk and child-chunk text by organization."""
    totals: dict[int, int] = {}
    chunk_stmt = (
        select(User.organization_id, func.coalesce(func.sum(col_bytes(DocumentChunk.text)), 0))
        .select_from(DocumentChunk)
        .join(KnowledgeDocument, DocumentChunk.document_id == KnowledgeDocument.id)
        .join(KnowledgeSpace, KnowledgeDocument.space_id == KnowledgeSpace.id)
        .join(User, KnowledgeSpace.user_id == User.id)
        .where(User.organization_id.isnot(None))
        .group_by(User.organization_id)
    )
    child_stmt = (
        select(User.organization_id, func.coalesce(func.sum(col_bytes(ChildChunk.content)), 0))
        .select_from(ChildChunk)
        .join(DocumentChunk, ChildChunk.parent_chunk_id == DocumentChunk.id)
        .join(KnowledgeDocument, DocumentChunk.document_id == KnowledgeDocument.id)
        .join(KnowledgeSpace, KnowledgeDocument.space_id == KnowledgeSpace.id)
        .join(User, KnowledgeSpace.user_id == User.id)
        .where(User.organization_id.isnot(None))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        chunk_stmt = chunk_stmt.where(User.organization_id == org_id)
        child_stmt = child_stmt.where(User.organization_id == org_id)
    add_maps(totals, await run_grouped(db, chunk_stmt))
    add_maps(totals, await run_grouped(db, child_stmt))
    return totals


async def grouped_showcase_spec_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum showcase post specs and descriptions by the author's organization."""
    stmt = (
        select(
            User.organization_id,
            func.coalesce(
                func.sum(col_bytes(ShowcasePost.spec) + col_bytes(ShowcasePost.description)),
                0,
            ),
        )
        .select_from(ShowcasePost)
        .join(User, ShowcasePost.author_id == User.id)
        .where(User.organization_id.isnot(None))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_learning_spec_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum Learning Space assignment, submission, sheet, and OCR specs."""
    totals: dict[int, int] = {}
    queries = (
        (
            LearningAssignment.organization_id,
            select(
                LearningAssignment.organization_id,
                func.coalesce(
                    func.sum(
                        col_bytes(LearningAssignment.instructions) + col_bytes(LearningAssignment.instruction_images)
                    ),
                    0,
                ),
            ).group_by(LearningAssignment.organization_id),
        ),
        (
            LearningSubmission.organization_id,
            select(
                LearningSubmission.organization_id,
                func.coalesce(
                    func.sum(
                        col_bytes(LearningSubmission.snapshot_spec)
                        + col_bytes(LearningSubmission.review_comment)
                        + col_bytes(LearningSubmission.review_scores)
                    ),
                    0,
                ),
            ).group_by(LearningSubmission.organization_id),
        ),
        (
            LearningSheetToken.organization_id,
            select(
                LearningSheetToken.organization_id,
                func.coalesce(func.sum(col_bytes(LearningSheetToken.course_spec)), 0),
            ).group_by(LearningSheetToken.organization_id),
        ),
        (
            LearningSheetCapture.organization_id,
            select(
                LearningSheetCapture.organization_id,
                func.coalesce(
                    func.sum(col_bytes(LearningSheetCapture.ocr_spec) + col_bytes(LearningSheetCapture.ocr_error)),
                    0,
                ),
            ).group_by(LearningSheetCapture.organization_id),
        ),
    )
    for org_column, stmt in queries:
        if org_id is not None:
            stmt = stmt.where(org_column == org_id)
        add_maps(totals, await run_grouped(db, stmt))
    return totals


async def grouped_preview_spec_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum generation-preview specs by organization."""
    org_expr = func.coalesce(GenerationPreviewLink.organization_id, User.organization_id)
    stmt = (
        select(org_expr, func.coalesce(func.sum(col_bytes(GenerationPreviewLink.spec)), 0))
        .select_from(GenerationPreviewLink)
        .outerjoin(User, GenerationPreviewLink.user_id == User.id)
        .where(org_expr.isnot(None))
        .group_by(org_expr)
    )
    if org_id is not None:
        stmt = stmt.where(org_expr == org_id)
    return await run_grouped(db, stmt)


async def grouped_library_demo_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum saved library-demo payloads by organization."""
    stmt = (
        user_org_sum(UserLibraryDemo.payload, col_bytes)
        .select_from(UserLibraryDemo)
        .join(
            User,
            UserLibraryDemo.user_id == User.id,
        )
    )
    if org_id is not None:
        stmt = stmt.where(User.organization_id == org_id)
    return await run_grouped(db, stmt)


async def grouped_zhihui_text_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum ZhiHui conversation plans and generation prompts by organization."""
    totals: dict[int, int] = {}
    conv_org = func.coalesce(ZhihuiConversation.organization_id, User.organization_id)
    conv_stmt = (
        select(
            conv_org,
            func.coalesce(
                func.sum(col_bytes(ZhihuiConversation.lesson_plan_json) + col_bytes(ZhihuiConversation.style_seed)),
                0,
            ),
        )
        .select_from(ZhihuiConversation)
        .outerjoin(User, ZhihuiConversation.user_id == User.id)
        .where(conv_org.isnot(None))
        .group_by(conv_org)
    )
    gen_org = func.coalesce(ZhihuiGeneration.organization_id, User.organization_id)
    gen_stmt = (
        select(
            gen_org,
            func.coalesce(
                func.sum(
                    col_bytes(ZhihuiGeneration.prompt)
                    + col_bytes(ZhihuiGeneration.enhanced_prompt)
                    + col_bytes(ZhihuiGeneration.teacher_script)
                ),
                0,
            ),
        )
        .select_from(ZhihuiGeneration)
        .outerjoin(User, ZhihuiGeneration.user_id == User.id)
        .where(gen_org.isnot(None))
        .group_by(gen_org)
    )
    if org_id is not None:
        conv_stmt = conv_stmt.where(conv_org == org_id)
        gen_stmt = gen_stmt.where(gen_org == org_id)
    add_maps(totals, await run_grouped(db, conv_stmt))
    add_maps(totals, await run_grouped(db, gen_stmt))
    return totals


async def grouped_classroom_text_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum Mind Classroom job specs and slide scripts by organization."""
    totals: dict[int, int] = {}
    job_org = func.coalesce(MindClassroomJob.organization_id, User.organization_id)
    job_stmt = (
        select(
            job_org,
            func.coalesce(
                func.sum(
                    col_bytes(MindClassroomJob.spec_snapshot)
                    + col_bytes(MindClassroomJob.settings)
                    + col_bytes(MindClassroomJob.result_json)
                    + col_bytes(MindClassroomJob.lesson_plan_json)
                ),
                0,
            ),
        )
        .select_from(MindClassroomJob)
        .join(User, MindClassroomJob.user_id == User.id)
        .where(job_org.isnot(None))
        .group_by(job_org)
    )
    slide_stmt = (
        select(
            job_org,
            func.coalesce(
                func.sum(col_bytes(MindClassroomSlide.teacher_script) + col_bytes(MindClassroomSlide.prompt)),
                0,
            ),
        )
        .select_from(MindClassroomSlide)
        .join(MindClassroomJob, MindClassroomSlide.job_id == MindClassroomJob.id)
        .join(User, MindClassroomSlide.user_id == User.id)
        .where(job_org.isnot(None))
        .group_by(job_org)
    )
    if org_id is not None:
        job_stmt = job_stmt.where(job_org == org_id)
        slide_stmt = slide_stmt.where(job_org == org_id)
    add_maps(totals, await run_grouped(db, job_stmt))
    add_maps(totals, await run_grouped(db, slide_stmt))
    return totals


async def grouped_kitty_text_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum Kitty one-sentence turn text by organization."""
    org_expr = func.coalesce(KittyOneSentenceTurn.organization_id, User.organization_id)
    stmt = (
        select(
            org_expr,
            func.coalesce(
                func.sum(col_bytes(KittyOneSentenceTurn.content) + col_bytes(KittyOneSentenceTurn.user_text)),
                0,
            ),
        )
        .select_from(KittyOneSentenceTurn)
        .join(User, KittyOneSentenceTurn.user_id == User.id)
        .where(org_expr.isnot(None))
        .group_by(org_expr)
    )
    if org_id is not None:
        stmt = stmt.where(org_expr == org_id)
    return await run_grouped(db, stmt)


async def grouped_comment_text_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum school-zone comments and library danmaku by organization."""
    totals: dict[int, int] = {}
    comment_stmt = (
        select(SharedDiagram.organization_id, func.coalesce(func.sum(col_bytes(SharedDiagramComment.content)), 0))
        .select_from(SharedDiagramComment)
        .join(SharedDiagram, SharedDiagramComment.diagram_id == SharedDiagram.id)
        .where(SharedDiagramComment.is_active.is_(True))
        .group_by(SharedDiagram.organization_id)
    )
    danmaku_stmt = (
        select(
            User.organization_id,
            func.coalesce(
                func.sum(col_bytes(LibraryDanmaku.content) + col_bytes(LibraryDanmaku.selected_text)),
                0,
            ),
        )
        .select_from(LibraryDanmaku)
        .join(User, LibraryDanmaku.user_id == User.id)
        .where(User.organization_id.isnot(None), LibraryDanmaku.is_active.is_(True))
        .group_by(User.organization_id)
    )
    reply_stmt = (
        select(User.organization_id, func.coalesce(func.sum(col_bytes(LibraryDanmakuReply.content)), 0))
        .select_from(LibraryDanmakuReply)
        .join(User, LibraryDanmakuReply.user_id == User.id)
        .where(User.organization_id.isnot(None), LibraryDanmakuReply.is_active.is_(True))
        .group_by(User.organization_id)
    )
    if org_id is not None:
        comment_stmt = comment_stmt.where(SharedDiagram.organization_id == org_id)
        danmaku_stmt = danmaku_stmt.where(User.organization_id == org_id)
        reply_stmt = reply_stmt.where(User.organization_id == org_id)
    add_maps(totals, await run_grouped(db, comment_stmt))
    add_maps(totals, await run_grouped(db, danmaku_stmt))
    add_maps(totals, await run_grouped(db, reply_stmt))
    return totals


async def grouped_vod_text_bytes(
    db: AsyncSession,
    col_bytes: ColumnBytesFn,
    org_id: int | None,
) -> dict[int, int]:
    """Sum VOD catalog titles and descriptions by organization."""
    stmt = select(
        VodMedia.organization_id,
        func.coalesce(func.sum(col_bytes(VodMedia.title) + col_bytes(VodMedia.description)), 0),
    ).group_by(VodMedia.organization_id)
    if org_id is not None:
        stmt = stmt.where(VodMedia.organization_id == org_id)
    return await run_grouped(db, stmt)
