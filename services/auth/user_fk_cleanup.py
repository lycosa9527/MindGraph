"""
Remove or nullify all database rows that reference a user before deleting the user row.

Call within an open AsyncSession in the same transaction as ``db.delete(user)``.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging

from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import UpdateNotificationDismissed
from models.domain.device import Device
from models.domain.diagrams import Diagram
from models.domain.dingtalk_staff_link import DingtalkStaffLink
from models.domain.generation_preview_link import GenerationPreviewLink
from models.domain.oauth_user_link import OauthUserLink
from models.domain.feature_access_control import FeatureAccessUserGrant
from models.domain.knowledge_space import KnowledgeSpace
from models.domain.library import (
    LibraryBookmark,
    LibraryDanmaku,
    LibraryDanmakuLike,
    LibraryDanmakuReply,
    LibraryDocument,
)
from models.domain.mindbot_usage import MindbotUsageEvent
from models.domain.mindmate_folders import MindmateConversationFolder, MindmateFolder
from models.domain.pinned_conversations import PinnedConversation
from models.domain.school_zone import (
    SharedDiagram,
    SharedDiagramComment,
    SharedDiagramLike,
)
from models.domain.thinking_coin import (
    ThinkingCoinCheckin,
    ThinkingCoinDailyActivity,
    ThinkingCoinLedger,
    ThinkingCoinWallet,
)
from models.domain.token_usage import TokenUsage
from models.domain.user_activity_log import UserActivityLog
from models.domain.user_usage_activity import UserUsageActivity
from models.domain.user_api_token import UserAPIToken
from models.domain.user_usage_stats import UserUsageStats
from models.domain.workshop_chat import ChatTopic
from services.online_collab.core.purge_user_collab import purge_user_from_active_collab
from services.redis.cache.redis_user_cache import user_cache
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, REDIS_ERRORS
from utils.db.rls_context import RlsContext, scoped_rls_context

logger = logging.getLogger(__name__)


async def _null_token_usage_user_id(db: AsyncSession, user_id: int) -> None:
    """Null token usage user id."""
    await db.execute(update(TokenUsage).where(TokenUsage.user_id == user_id).values(user_id=None))


async def _null_mindbot_linked_user(db: AsyncSession, user_id: int) -> None:
    """Null mindbot linked user."""
    await db.execute(
        update(MindbotUsageEvent).where(MindbotUsageEvent.linked_user_id == user_id).values(linked_user_id=None)
    )


async def _delete_community_for_user(db: AsyncSession, user_id: int) -> None:
    """Delete leftover community-share rows so users.id can be deleted."""
    uid = {"uid": user_id}
    await db.execute(
        text(
            "DELETE FROM community_post_comments WHERE user_id = :uid OR post_id IN "
            "(SELECT id FROM community_posts WHERE author_id = :uid)"
        ),
        uid,
    )
    await db.execute(
        text(
            "DELETE FROM community_post_likes WHERE user_id = :uid OR post_id IN "
            "(SELECT id FROM community_posts WHERE author_id = :uid)"
        ),
        uid,
    )
    await db.execute(text("DELETE FROM community_posts WHERE author_id = :uid"), uid)


async def _delete_school_zone_for_user(db: AsyncSession, user_id: int) -> None:
    """Delete school zone for user."""
    dsub = select(SharedDiagram.id).where(SharedDiagram.author_id == user_id).scalar_subquery()
    await db.execute(delete(SharedDiagramComment).where(SharedDiagramComment.diagram_id.in_(dsub)))
    await db.execute(delete(SharedDiagramLike).where(SharedDiagramLike.diagram_id.in_(dsub)))
    await db.execute(delete(SharedDiagramLike).where(SharedDiagramLike.user_id == user_id))
    await db.execute(delete(SharedDiagramComment).where(SharedDiagramComment.user_id == user_id))
    await db.execute(delete(SharedDiagram).where(SharedDiagram.author_id == user_id))


async def _delete_library_for_user(db: AsyncSession, user_id: int) -> None:
    """Delete library for user."""
    await db.execute(delete(LibraryDanmakuLike).where(LibraryDanmakuLike.user_id == user_id))
    await db.execute(delete(LibraryDanmakuReply).where(LibraryDanmakuReply.user_id == user_id))
    await db.execute(delete(LibraryDanmaku).where(LibraryDanmaku.user_id == user_id))
    await db.execute(delete(LibraryBookmark).where(LibraryBookmark.user_id == user_id))
    await db.execute(delete(LibraryDocument).where(LibraryDocument.uploader_id == user_id))


async def _delete_debate_for_user(db: AsyncSession, user_id: int) -> None:
    """Remove debate rows where user owns a session or participates as a person."""
    uid = {"uid": user_id}
    await db.execute(
        text(
            "UPDATE debate_messages SET parent_message_id = NULL "
            "WHERE session_id IN (SELECT id FROM debate_sessions WHERE user_id = :uid)"
        ),
        uid,
    )
    await db.execute(
        text("DELETE FROM debate_judgments WHERE session_id IN (SELECT id FROM debate_sessions WHERE user_id = :uid)"),
        uid,
    )
    await db.execute(
        text("DELETE FROM debate_messages WHERE session_id IN (SELECT id FROM debate_sessions WHERE user_id = :uid)"),
        uid,
    )
    await db.execute(
        text(
            "DELETE FROM debate_participants WHERE session_id IN (SELECT id FROM debate_sessions WHERE user_id = :uid)"
        ),
        uid,
    )
    await db.execute(text("DELETE FROM debate_sessions WHERE user_id = :uid"), uid)
    await db.execute(
        text(
            "DELETE FROM debate_judgments WHERE judge_participant_id IN "
            "(SELECT id FROM debate_participants WHERE user_id = :uid) "
            "OR (best_debater_id IN "
            "(SELECT id FROM debate_participants WHERE user_id = :uid))"
        ),
        uid,
    )
    await db.execute(
        text(
            "UPDATE debate_messages SET parent_message_id = NULL "
            "WHERE participant_id IN "
            "(SELECT id FROM debate_participants WHERE user_id = :uid)"
        ),
        uid,
    )
    await db.execute(
        text(
            "DELETE FROM debate_messages WHERE participant_id IN "
            "(SELECT id FROM debate_participants WHERE user_id = :uid)"
        ),
        uid,
    )
    await db.execute(text("DELETE FROM debate_participants WHERE user_id = :uid"), uid)


async def _delete_workshop_for_user(db: AsyncSession, user_id: int) -> None:
    """Clear workshop / chat rows so users.id can be deleted."""
    uid = {"uid": user_id}
    await db.execute(
        text("DELETE FROM direct_messages WHERE sender_id = :uid OR recipient_id = :uid"),
        uid,
    )
    await db.execute(text("DELETE FROM message_reactions WHERE user_id = :uid"), uid)
    await db.execute(text("DELETE FROM starred_messages WHERE user_id = :uid"), uid)
    await db.execute(text("DELETE FROM file_attachments WHERE uploader_id = :uid"), uid)
    await db.execute(text("DELETE FROM user_topic_preferences WHERE user_id = :uid"), uid)
    await db.execute(text("DELETE FROM channel_members WHERE user_id = :uid"), uid)

    await db.execute(
        text(
            "UPDATE chat_messages SET parent_id = NULL WHERE parent_id IN "
            "(SELECT id FROM chat_messages WHERE sender_id = :uid)"
        ),
        uid,
    )
    await db.execute(text("DELETE FROM chat_messages WHERE sender_id = :uid"), uid)
    await db.execute(delete(ChatTopic).where(ChatTopic.created_by == user_id))

    for _ in range(64):
        res = await db.execute(
            text(
                """
                DELETE FROM chat_channels c
                WHERE c.created_by = :uid
                AND NOT EXISTS (SELECT 1 FROM chat_channels ch WHERE ch.parent_id = c.id)
                """
            ),
            uid,
        )
        if getattr(res, "rowcount", 0) == 0:
            break
    else:
        logger.warning("[UserFkCleanup] channel leaf loop did not finish for user %s", user_id)
    rem = await db.execute(text("SELECT 1 FROM chat_channels WHERE created_by = :uid LIMIT 1"), uid)
    if rem.first():
        await db.execute(text("DELETE FROM chat_channels WHERE created_by = :uid"), uid)


async def _delete_dingtalk_staff_links_for_user(db: AsyncSession, user_id: int) -> None:
    """Delete DingTalk staff links for user."""
    await db.execute(delete(DingtalkStaffLink).where(DingtalkStaffLink.user_id == user_id))


async def _delete_oauth_links_for_user(db: AsyncSession, user_id: int) -> None:
    """Delete OAuth identity links before the user row goes away."""
    await db.execute(delete(OauthUserLink).where(OauthUserLink.user_id == user_id))


async def _delete_generation_preview_links_for_user(db: AsyncSession, user_id: int) -> None:
    """Delete preview specs so SET NULL does not fail the owner policy."""
    await db.execute(delete(GenerationPreviewLink).where(GenerationPreviewLink.user_id == user_id))


async def _delete_thinking_coins_for_user(db: AsyncSession, user_id: int) -> None:
    """Delete thinking-coin rows."""
    await db.execute(delete(ThinkingCoinLedger).where(ThinkingCoinLedger.user_id == user_id))
    await db.execute(delete(ThinkingCoinCheckin).where(ThinkingCoinCheckin.user_id == user_id))
    await db.execute(delete(ThinkingCoinDailyActivity).where(ThinkingCoinDailyActivity.user_id == user_id))
    await db.execute(delete(ThinkingCoinWallet).where(ThinkingCoinWallet.user_id == user_id))


async def delete_user_fk_dependent_rows(db: AsyncSession, user_id: int) -> None:
    """
    Delete child rows and null FKs that would block ``DELETE FROM users`` for this id.

    The caller has already authorized deleting this user. The cleanup runs in
    system mode: many of these rows are owner-only or platform-admin-only under
    RLS, so an admin panel session would match zero rows and the user delete
    would then fail on a foreign key. The caller's context is restored after.
    """
    async with scoped_rls_context(db, RlsContext.system_bootstrap()):
        await _delete_user_rows(db, user_id)


async def evict_deleted_user(user_id: int, phone: str | None, email: str | None) -> None:
    """Remove worker-local and Redis state only after the delete commits."""
    try:
        purge_user_from_active_collab(user_id)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("Editor cleanup failed for deleted user %s: %s", user_id, exc)
    try:
        if not await user_cache.invalidate(user_id, phone, email, deleted=True):
            logger.warning("User cache unavailable after deleting user %s", user_id)
    except REDIS_ERRORS as exc:
        logger.warning("Cache cleanup failed for deleted user %s: %s", user_id, exc)


async def _delete_user_rows(db: AsyncSession, user_id: int) -> None:
    await _null_token_usage_user_id(db, user_id)
    await _null_mindbot_linked_user(db, user_id)

    await db.execute(update(Device).where(Device.student_id == user_id).values(student_id=None))
    await db.execute(delete(UserAPIToken).where(UserAPIToken.user_id == user_id))
    await db.execute(delete(UpdateNotificationDismissed).where(UpdateNotificationDismissed.user_id == user_id))
    await db.execute(delete(FeatureAccessUserGrant).where(FeatureAccessUserGrant.user_id == user_id))
    await db.execute(delete(PinnedConversation).where(PinnedConversation.user_id == user_id))
    await db.execute(delete(MindmateConversationFolder).where(MindmateConversationFolder.user_id == user_id))
    await db.execute(delete(MindmateFolder).where(MindmateFolder.user_id == user_id))
    await db.execute(delete(UserUsageStats).where(UserUsageStats.user_id == user_id))
    await db.execute(delete(UserActivityLog).where(UserActivityLog.user_id == user_id))
    await db.execute(delete(UserUsageActivity).where(UserUsageActivity.user_id == user_id))
    await _delete_dingtalk_staff_links_for_user(db, user_id)
    await _delete_oauth_links_for_user(db, user_id)
    await _delete_generation_preview_links_for_user(db, user_id)
    await db.execute(delete(Diagram).where(Diagram.user_id == user_id))
    await _delete_thinking_coins_for_user(db, user_id)

    # Legacy dumps may still have these FK families. They are not part of
    # the current ORM baseline and referencing a missing table aborts PG.
    legacy = await db.execute(
        text("SELECT to_regclass('community_posts') IS NOT NULL, to_regclass('debate_sessions') IS NOT NULL")
    )
    has_community, has_debates = legacy.one()
    if has_community:
        await _delete_community_for_user(db, user_id)
    await _delete_school_zone_for_user(db, user_id)
    await _delete_library_for_user(db, user_id)
    if has_debates:
        await _delete_debate_for_user(db, user_id)

    ks = (await db.execute(select(KnowledgeSpace).where(KnowledgeSpace.user_id == user_id))).scalar_one_or_none()
    if ks is not None:
        await db.delete(ks)

    await _delete_workshop_for_user(db, user_id)
