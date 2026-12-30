"""
Keep MindMate seminars in each participant's library, live or ended.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.mindmate_seminar import (
    MindmateSeminarMember,
    MindmateSeminarMessage,
    MindmateSeminarSession,
)
from services.features.mindmate_seminar.config import (
    MINDMATE_COLLAB_LIBRARY_LIST_LIMIT,
    MINDMATE_COLLAB_LIBRARY_MESSAGE_LIMIT,
)
from services.features.mindmate_seminar.library_cards import attach_library_card_fields
from services.features.mindmate_seminar.message_history import serialize_message_row
from services.features.mindmate_seminar.org_listing import attach_cross_school_flags
from services.features.mindmate_seminar.read_cursors import list_read_cursors
from utils.db.session_open import system_rls_session, user_rls_session

logger = logging.getLogger(__name__)


def finished_seminar_save_block_reason(
    *,
    ended_at: Optional[datetime],
    owner_user_id: int,
    actor_user_id: int,
) -> Optional[str]:
    """Return why this actor cannot save the seminar, or None when save is allowed."""
    if owner_user_id != actor_user_id:
        return "not_owner"
    if ended_at is None:
        return "still_live"
    return None


def _iso_timestamp(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    text = value.isoformat()
    if value.tzinfo is None:
        return f"{text}Z"
    return text


_TITLE_MAX_LENGTH = 200


def normalize_saved_seminar_title(raw: str) -> str:
    """Trim a seminar title. Empty means the caller must reject it."""
    return raw.strip()


def saved_seminar_title_error(raw: str) -> Optional[str]:
    """Return why a title cannot be stored, or None when it is usable."""
    title = normalize_saved_seminar_title(raw)
    if not title:
        return "empty_title"
    if len(title) > _TITLE_MAX_LENGTH:
        return "title_too_long"
    return None


def saved_seminar_edit_block_reason(
    *,
    owner_user_id: int,
    actor_user_id: int,
    library_saved_at: Optional[datetime],
    ended_at: Optional[datetime],
) -> Optional[str]:
    """Return why this actor cannot rename or delete an ended seminar they hosted."""
    del library_saved_at
    if owner_user_id != actor_user_id:
        return "not_found"
    if ended_at is None:
        return "still_live"
    return None


def viewer_may_open_saved_seminar(
    *,
    owner_user_id: int,
    viewer_user_id: int,
    is_member: bool,
) -> bool:
    """True when this person may open a seminar they hosted or joined."""
    if viewer_user_id == owner_user_id:
        return True
    return is_member


def merge_library_sessions(
    listed: Sequence[MindmateSeminarSession],
    live: Sequence[MindmateSeminarSession],
) -> List[MindmateSeminarSession]:
    """Keep recency order, then append live rooms the list window dropped."""
    merged = list(listed)
    seen = {str(session.id) for session in listed}
    for session in live:
        session_id = str(session.id)
        if session_id in seen:
            continue
        seen.add(session_id)
        merged.append(session)
    return merged


def saved_seminar_summary(
    session: MindmateSeminarSession,
    viewer_user_id: int,
) -> Dict[str, Any]:
    """JSON row for one person's saved-seminar list and transcript header."""
    owned = session.owner_user_id == viewer_user_id
    return {
        "session_id": session.id,
        "title": session.title,
        "visibility": session.visibility,
        "pinned": bool(session.library_pinned) if owned else False,
        "owned": owned,
        "code": session.code,
        "live": session.ended_at is None,
        "started_at": _iso_timestamp(session.started_at),
        "ended_at": _iso_timestamp(session.ended_at),
        "library_saved_at": _iso_timestamp(session.library_saved_at),
    }


async def save_finished_seminar_for_owner(
    session_id: str,
    owner_user_id: int,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Mark an ended seminar as saved for its owner. Idempotent."""
    async with user_rls_session(owner_user_id) as db:
        session = (
            await db.execute(
                select(MindmateSeminarSession).where(MindmateSeminarSession.id == session_id),
            )
        ).scalar_one_or_none()
        if session is None:
            return None, "not_found"
        reason = finished_seminar_save_block_reason(
            ended_at=session.ended_at,
            owner_user_id=session.owner_user_id,
            actor_user_id=owner_user_id,
        )
        if reason == "not_owner":
            return None, "not_found"
        if reason:
            return None, reason
        if session.library_saved_at is None:
            session.library_saved_at = datetime.now(tz=UTC)
            await db.commit()
            await db.refresh(session)
            logger.info("[MindmateSeminar] saved to library session=%s owner=%s", session_id, owner_user_id)
        return saved_seminar_summary(session, owner_user_id), None


async def remove_finished_seminar_from_library(
    session_id: str,
    owner_user_id: int,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Drop My library membership. The ended transcript stays in recent records."""
    async with user_rls_session(owner_user_id) as db:
        session = (
            await db.execute(
                select(MindmateSeminarSession).where(MindmateSeminarSession.id == session_id),
            )
        ).scalar_one_or_none()
        if session is None:
            return None, "not_found"
        reason = finished_seminar_save_block_reason(
            ended_at=session.ended_at,
            owner_user_id=session.owner_user_id,
            actor_user_id=owner_user_id,
        )
        if reason == "not_owner":
            return None, "not_found"
        if reason:
            return None, reason
        if session.library_saved_at is not None:
            session.library_saved_at = None
            await db.commit()
            await db.refresh(session)
            logger.info(
                "[MindmateSeminar] removed from library session=%s owner=%s",
                session_id,
                owner_user_id,
            )
        return saved_seminar_summary(session, owner_user_id), None


async def list_saved_seminars(user_id: int) -> List[Dict[str, Any]]:
    """Return seminars this person hosted or accepted, live or ended.

    Uses a system session because a joiner is not the owner, and a network
    room is not visible to every joiner under the session row policy. The
    filter is the access check: owner, or an accepted member. A pending
    invite does not keep the transcript.
    """
    owner_pin = case(
        (
            and_(
                MindmateSeminarSession.owner_user_id == user_id,
                MindmateSeminarSession.library_pinned.is_(True),
            ),
            1,
        ),
        else_=0,
    )
    member_of = (
        select(MindmateSeminarMember.session_id)
        .where(
            MindmateSeminarMember.session_id == MindmateSeminarSession.id,
            MindmateSeminarMember.user_id == user_id,
            MindmateSeminarMember.accepted.is_(True),
        )
        .exists()
    )
    live_member = (
        select(MindmateSeminarMember.session_id)
        .where(
            MindmateSeminarMember.session_id == MindmateSeminarSession.id,
            MindmateSeminarMember.user_id == user_id,
            MindmateSeminarMember.accepted.is_(True),
            MindmateSeminarMember.left_at.is_(None),
        )
        .exists()
    )
    recency = func.coalesce(
        MindmateSeminarSession.library_saved_at,
        MindmateSeminarSession.ended_at,
        MindmateSeminarSession.started_at,
    )
    async with system_rls_session() as db:
        rows = (
            (
                await db.execute(
                    select(MindmateSeminarSession)
                    .where(
                        or_(
                            MindmateSeminarSession.owner_user_id == user_id,
                            member_of,
                        ),
                    )
                    .order_by(
                        owner_pin.desc(),
                        recency.desc(),
                    )
                    .limit(MINDMATE_COLLAB_LIBRARY_LIST_LIMIT),
                )
            )
            .scalars()
            .all()
        )
        live_rows = (
            (
                await db.execute(
                    select(MindmateSeminarSession).where(
                        MindmateSeminarSession.ended_at.is_(None),
                        or_(
                            MindmateSeminarSession.owner_user_id == user_id,
                            live_member,
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
        merged_rows = merge_library_sessions(rows, live_rows)
        summaries = [saved_seminar_summary(row, user_id) for row in merged_rows]
        return await attach_library_card_fields(summaries, merged_rows, db)


async def _load_transcript(db: AsyncSession, session_id: str) -> Tuple[List[Dict[str, Any]], bool]:
    limit = MINDMATE_COLLAB_LIBRARY_MESSAGE_LIMIT
    count = int(
        await db.scalar(
            select(func.count())
            .select_from(MindmateSeminarMessage)
            .where(MindmateSeminarMessage.session_id == session_id),
        )
        or 0
    )
    truncated = count > limit
    stmt = (
        select(MindmateSeminarMessage, User.name, User.phone, User.email)
        .join(User, User.id == MindmateSeminarMessage.sender_user_id, isouter=True)
        .where(MindmateSeminarMessage.session_id == session_id)
        .order_by(MindmateSeminarMessage.id.asc())
    )
    if truncated:
        stmt = stmt.offset(count - limit)
    rows = (await db.execute(stmt)).all()
    messages = [
        serialize_message_row(message, owner_name, owner_phone, owner_email)
        for message, owner_name, owner_phone, owner_email in rows
    ]
    return messages, truncated


async def _viewer_is_member(db: AsyncSession, session_id: str, user_id: int) -> bool:
    """True when this person accepted a seat. A pending invite is not a member."""
    found = await db.scalar(
        select(MindmateSeminarMember.user_id).where(
            MindmateSeminarMember.session_id == session_id,
            MindmateSeminarMember.user_id == user_id,
            MindmateSeminarMember.accepted.is_(True),
        ),
    )
    return found is not None


async def load_saved_seminar(
    session_id: str,
    user_id: int,
) -> Optional[Dict[str, Any]]:
    """Return one saved seminar and its transcript for a host or a joiner."""
    async with system_rls_session() as db:
        session = (
            await db.execute(
                select(MindmateSeminarSession).where(MindmateSeminarSession.id == session_id),
            )
        ).scalar_one_or_none()
        if session is None:
            return None
        is_member = await _viewer_is_member(db, session_id, user_id)
        if not viewer_may_open_saved_seminar(
            owner_user_id=session.owner_user_id,
            viewer_user_id=user_id,
            is_member=is_member,
        ):
            return None
        summary = saved_seminar_summary(session, user_id)
        await attach_cross_school_flags([summary], db)
        messages, truncated = await _load_transcript(db, session_id)
        read_cursors = await list_read_cursors(db, session_id)
        seminar_live = session.ended_at is None
        seminar_code = session.code
        seminar_owner_id = session.owner_user_id
    return {
        "session": summary,
        "messages": messages,
        "truncated": truncated,
        "read_cursors": read_cursors,
        "live": seminar_live,
        "code": seminar_code,
        "owner_user_id": seminar_owner_id,
    }


async def _owned_saved_session(
    db: AsyncSession,
    session_id: str,
    owner_user_id: int,
) -> Tuple[Optional[MindmateSeminarSession], Optional[str]]:
    session = (
        await db.execute(
            select(MindmateSeminarSession).where(MindmateSeminarSession.id == session_id),
        )
    ).scalar_one_or_none()
    if session is None:
        return None, "not_found"
    reason = saved_seminar_edit_block_reason(
        owner_user_id=session.owner_user_id,
        actor_user_id=owner_user_id,
        library_saved_at=session.library_saved_at,
        ended_at=session.ended_at,
    )
    if reason:
        return None, reason
    return session, None


async def update_saved_seminar(
    session_id: str,
    owner_user_id: int,
    *,
    title: Optional[str] = None,
    pinned: Optional[bool] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Rename and/or pin a saved seminar. Returns the updated row, or an error code."""
    if title is None and pinned is None:
        return None, "empty_update"
    if title is not None:
        title_error = saved_seminar_title_error(title)
        if title_error:
            return None, title_error
        title = normalize_saved_seminar_title(title)
    async with user_rls_session(owner_user_id) as db:
        session, reason = await _owned_saved_session(db, session_id, owner_user_id)
        if reason or session is None:
            return None, reason or "not_found"
        if title is not None:
            session.title = title
        if pinned is not None:
            if session.library_saved_at is None:
                return None, "not_found"
            session.library_pinned = pinned
        await db.commit()
        await db.refresh(session)
        logger.info("[MindmateSeminar] library updated session=%s owner=%s", session_id, owner_user_id)
        return saved_seminar_summary(session, owner_user_id), None


async def delete_saved_seminar(session_id: str, owner_user_id: int) -> Optional[str]:
    """Remove a saved seminar and its transcript. None means it was deleted.

    System mode is required for the cascade. User mode can see this session
    but not other people's messages or member rows, and those hidden rows
    still block the foreign keys. The owner check below is the access control.
    """
    async with system_rls_session() as db:
        session, reason = await _owned_saved_session(db, session_id, owner_user_id)
        if reason or session is None:
            return reason or "not_found"
        await db.delete(session)
        await db.commit()
    logger.info("[MindmateSeminar] library deleted session=%s owner=%s", session_id, owner_user_id)
    return None
