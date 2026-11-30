"""
Live seminar list and close for the school dashboard.

Seminar RLS hides closed and cross-school rooms from teachers who are not in
them. After the panel has authorized this school, the list and close run in
system mode so a school manager can see and end every live room of that school.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TypedDict

from sqlalchemy import select

from models.domain.auth import User
from models.domain.mindmate_seminar import MindmateSeminarSession
from services.features.mindmate_seminar.config import MINDMATE_COLLAB_MAX_ORG_CONCURRENT_SESSIONS
from services.features.mindmate_seminar.manager_access import get_mindmate_seminar_manager
from services.features.mindmate_seminar.redis_keys import normalize_collab_code
from services.online_collab.lifecycle.online_collab_visibility_helpers import (
    ONLINE_COLLAB_VISIBILITY_ORGANIZATION,
)
from utils.db.session_open import system_rls_session


class SchoolSeminarRow(TypedDict):
    """One live seminar on the school dashboard."""

    session_id: str
    code: str
    title: str
    owner_name: str
    visibility: str
    started_at: str
    participant_count: int


class SchoolSeminarList(TypedDict):
    """Live seminars for one school, plus the school-seminar cap."""

    seminars: list[SchoolSeminarRow]
    live_count: int
    org_live_count: int
    org_live_limit: int


def _iso_z(value: datetime) -> str:
    """UTC timestamp with a Z suffix."""
    aware = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return aware.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _owner_label(name: str | None, phone: str | None, email: str | None, owner_user_id: int) -> str:
    """Host label from the user row, else the user id."""
    display = (name or phone or email or "").strip()
    return display or str(owner_user_id)


async def list_school_live_seminars(organization_id: int) -> SchoolSeminarList:
    """Return every live seminar hosted by this school."""
    async with system_rls_session() as db:
        result = await db.execute(
            select(MindmateSeminarSession, User.name, User.phone, User.email)
            .outerjoin(User, User.id == MindmateSeminarSession.owner_user_id)
            .where(
                MindmateSeminarSession.organization_id == organization_id,
                MindmateSeminarSession.ended_at.is_(None),
            )
            .order_by(MindmateSeminarSession.started_at.desc()),
        )
        rows = result.all()

    codes = [normalize_collab_code(session.code) for session, *_owner in rows]
    counts: dict[str, int] = {}
    if codes:
        counts = await get_mindmate_seminar_manager().participant_counts_for_codes(codes)
    seminars: list[SchoolSeminarRow] = []
    org_live_count = 0
    for session, name, phone, email in rows:
        if session.visibility == ONLINE_COLLAB_VISIBILITY_ORGANIZATION:
            org_live_count += 1
        code = normalize_collab_code(session.code)
        seminars.append(
            {
                "session_id": session.id,
                "code": code,
                "title": session.title,
                "owner_name": _owner_label(name, phone, email, int(session.owner_user_id)),
                "visibility": session.visibility,
                "started_at": _iso_z(session.started_at),
                "participant_count": int(counts.get(code, 0)),
            }
        )
    return {
        "seminars": seminars,
        "live_count": len(seminars),
        "org_live_count": org_live_count,
        "org_live_limit": MINDMATE_COLLAB_MAX_ORG_CONCURRENT_SESSIONS,
    }


async def close_school_live_seminar(
    session_id: str,
    actor_user_id: int,
    organization_id: int,
) -> bool:
    """End one live seminar when it belongs to this school."""
    async with system_rls_session() as db:
        session = (
            await db.execute(
                select(MindmateSeminarSession).where(MindmateSeminarSession.id == session_id),
            )
        ).scalar_one_or_none()
    if session is None or session.organization_id != organization_id:
        return False
    if session.ended_at is not None:
        return True
    return await get_mindmate_seminar_manager().stop_session(
        session_id,
        actor_user_id,
        reason="school_admin",
    )
