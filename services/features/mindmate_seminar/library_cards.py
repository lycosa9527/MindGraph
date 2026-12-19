"""
Card fields for the MindMate seminar library list.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.mindmate_seminar import (
    MindmateSeminarMember,
    MindmateSeminarMessage,
    MindmateSeminarSession,
)
from services.features.mindmate_seminar.org_listing import attach_cross_school_flags
from services.features.mindmate_seminar.participant_faces import participant_face_payload
from utils.db.session_open import system_rls_session


def _iso_timestamp(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    text = value.isoformat()
    if value.tzinfo is None:
        return f"{text}Z"
    return text


def library_card_members(
    owner_user_id: int,
    owner_name: Optional[str],
    member_rows: Sequence[Tuple[int, Optional[str]]],
) -> List[Dict[str, Any]]:
    """Owner first, then accepted members, without repeating the host."""
    members = [participant_face_payload(owner_user_id, owner_name, None)]
    seen = {owner_user_id}
    for user_id, name in member_rows:
        if user_id in seen:
            continue
        seen.add(user_id)
        members.append(participant_face_payload(user_id, name, None))
    return members


async def _last_message_times(db: AsyncSession, session_ids: Sequence[str]) -> Dict[str, datetime]:
    """Latest persisted chat time for each seminar."""
    rows = (
        await db.execute(
            select(
                MindmateSeminarMessage.session_id,
                func.max(MindmateSeminarMessage.created_at),
            )
            .where(MindmateSeminarMessage.session_id.in_(list(session_ids)))
            .group_by(MindmateSeminarMessage.session_id)
        )
    ).all()
    times: Dict[str, datetime] = {}
    for session_id, created_at in rows:
        if created_at is not None:
            times[str(session_id)] = created_at
    return times


async def _accepted_member_ids(db: AsyncSession, session_ids: Sequence[str]) -> Dict[str, List[int]]:
    """Accepted seats in join order. Pending invites stay off the card."""
    rows = (
        await db.execute(
            select(MindmateSeminarMember.session_id, MindmateSeminarMember.user_id)
            .where(
                MindmateSeminarMember.session_id.in_(list(session_ids)),
                MindmateSeminarMember.accepted.is_(True),
            )
            .order_by(MindmateSeminarMember.joined_at.asc())
        )
    ).all()
    grouped: Dict[str, List[int]] = {session_id: [] for session_id in session_ids}
    for session_id, user_id in rows:
        grouped.setdefault(str(session_id), []).append(int(user_id))
    return grouped


async def _user_names(db: AsyncSession, user_ids: Sequence[int]) -> Dict[int, Optional[str]]:
    """Display names for hosts and members, including other schools."""
    unique = list(dict.fromkeys(user_id for user_id in user_ids if user_id > 0))
    if not unique:
        return {}
    rows = (await db.execute(select(User.id, User.name).where(User.id.in_(unique)))).all()
    return {int(user_id): name for user_id, name in rows}


async def _attach_library_card_fields(
    db: AsyncSession,
    summaries: List[Dict[str, Any]],
    sessions: Sequence[MindmateSeminarSession],
) -> List[Dict[str, Any]]:
    """Fill card fields using an already-open system session."""
    session_ids = [str(session.id) for session in sessions]
    owners = {str(session.id): int(session.owner_user_id) for session in sessions}
    last_messages = await _last_message_times(db, session_ids)
    member_ids = await _accepted_member_ids(db, session_ids)
    name_ids = list(owners.values())
    for ids in member_ids.values():
        name_ids.extend(ids)
    names = await _user_names(db, name_ids)
    for summary in summaries:
        session_id = str(summary.get("session_id") or "")
        owner_id = owners.get(session_id, 0)
        roster = [(user_id, names.get(user_id)) for user_id in member_ids.get(session_id, [])]
        summary["last_message_at"] = _iso_timestamp(last_messages.get(session_id))
        summary["members"] = library_card_members(owner_id, names.get(owner_id), roster)
    return await attach_cross_school_flags(summaries, db)


async def attach_library_card_fields(
    summaries: List[Dict[str, Any]],
    sessions: Sequence[MindmateSeminarSession],
    db: Optional[AsyncSession] = None,
) -> List[Dict[str, Any]]:
    """Add last message time, roster, and cross-school flag to library rows."""
    if not summaries:
        return summaries
    if db is not None:
        return await _attach_library_card_fields(db, summaries, sessions)
    async with system_rls_session() as session:
        return await _attach_library_card_fields(session, summaries, sessions)
