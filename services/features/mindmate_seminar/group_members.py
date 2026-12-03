"""
Closed membership for a school seminar.

An organization room with no invited seats stays open to that school. A row
with ``invited`` false only records that a colleague came in, so the host's
history seat does not lock the room. Inviting colleagues, or starting a public
room, sets ``invited`` and keeps everyone already inside.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Mapping, Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from models.domain.auth import Organization, User
from models.domain.mindmate_seminar import MindmateSeminarMember, MindmateSeminarSession
from services.features.mindmate_seminar.brief_edit import sync_seminar_brief_people
from services.features.mindmate_seminar.config import MINDMATE_COLLAB_MAX_PARTICIPANTS
from services.features.mindmate_seminar.seminar_roles import (
    SEMINAR_ROLE_LEADER,
    SEMINAR_ROLE_OBSERVER,
    SEMINAR_ROLE_UNASSIGNED,
    effective_seminar_role,
    normalize_seminar_role,
    resolve_seminar_leader_id,
    seminar_role_is_readonly,
)
from services.online_collab.lifecycle.online_collab_visibility_helpers import (
    ONLINE_COLLAB_VISIBILITY_NETWORK,
)
from services.utils.typing_helpers import result_rowcount
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)


def normalize_group_member_ids(owner_id: int, raw_ids: Sequence[int], limit: int) -> list[int]:
    """Owner first, then unique positive ids, capped at the room size."""
    ordered = [int(owner_id)]
    seen = {int(owner_id)}
    cap = max(int(limit), 1)
    for raw in raw_ids:
        try:
            user_id = int(raw)
        except (TypeError, ValueError):
            continue
        if user_id <= 0 or user_id in seen:
            continue
        if len(ordered) >= cap:
            break
        seen.add(user_id)
        ordered.append(user_id)
    return ordered


async def list_member_acceptance(session_id: str) -> dict[int, bool]:
    """Return accepted flag keyed by user id. Missing rows are not pending."""
    async with system_rls_session() as db:
        rows = await db.execute(
            select(MindmateSeminarMember.user_id, MindmateSeminarMember.accepted).where(
                MindmateSeminarMember.session_id == session_id
            )
        )
        return {int(user_id): bool(accepted) for user_id, accepted in rows.all()}


async def list_member_joined_at(session_id: str) -> dict[int, datetime | None]:
    """Return each seat's join time so the brief and the info card share one order."""
    async with system_rls_session() as db:
        rows = await db.execute(
            select(MindmateSeminarMember.user_id, MindmateSeminarMember.joined_at).where(
                MindmateSeminarMember.session_id == session_id
            )
        )
        return {int(user_id): joined_at for user_id, joined_at in rows.all()}


async def accepted_member_ids(session_id: str) -> list[int]:
    """Members who may enter. Pending cross-school invites are excluded."""
    acceptance = await list_member_acceptance(session_id)
    return [user_id for user_id, accepted in acceptance.items() if accepted]


async def member_is_pending(session_id: str, user_id: int) -> bool:
    """True when this teacher was invited and has not agreed yet."""
    acceptance = await list_member_acceptance(session_id)
    return acceptance.get(int(user_id)) is False


async def external_invite_ids(
    organization_id: int | None,
    user_ids: Sequence[int],
    owner_id: int,
) -> set[int]:
    """Teachers outside the host school must agree before they can enter."""
    wanted = []
    seen: set[int] = set()
    for raw in user_ids:
        try:
            user_id = int(raw)
        except (TypeError, ValueError):
            continue
        if user_id <= 0 or user_id == int(owner_id) or user_id in seen:
            continue
        seen.add(user_id)
        wanted.append(user_id)
    if not wanted:
        return set()
    async with system_rls_session() as db:
        rows = await db.execute(select(User.id, User.organization_id).where(User.id.in_(wanted)))
    pending: set[int] = set()
    for user_id, org_id in rows.all():
        same_school = organization_id is not None and org_id is not None and int(org_id) == int(organization_id)
        if not same_school:
            pending.add(int(user_id))
    return pending


async def seminar_host_org_label(organization_id: int | None) -> str:
    """Display name of the school that owns the seminar."""
    if organization_id is None:
        return ""
    async with system_rls_session() as db:
        row = (
            await db.execute(
                select(Organization.display_name, Organization.name).where(Organization.id == int(organization_id))
            )
        ).one_or_none()
    if row is None:
        return ""
    display_name, name = row
    return str(display_name or name or "").strip()


async def list_group_member_ids(session_id: str) -> list[int]:
    """Return every member row, including colleagues who only walked into an open room."""
    async with system_rls_session() as db:
        rows = await db.execute(
            select(MindmateSeminarMember.user_id).where(MindmateSeminarMember.session_id == session_id)
        )
        return [int(row[0]) for row in rows.all()]


async def list_invited_member_ids(session_id: str) -> list[int]:
    """Return seats on the closed invite list. Empty means an organization room is still open."""
    async with system_rls_session() as db:
        rows = await db.execute(
            select(MindmateSeminarMember.user_id).where(
                MindmateSeminarMember.session_id == session_id,
                MindmateSeminarMember.invited.is_(True),
            )
        )
        return [int(row[0]) for row in rows.all()]


async def seminar_room_is_closed(session_id: str, visibility: str) -> bool:
    """True when entry is limited to the invite roster."""
    if visibility == ONLINE_COLLAB_VISIBILITY_NETWORK:
        return True
    return bool(await list_invited_member_ids(session_id))


async def user_is_accepted_member(session_id: str, user_id: int) -> bool:
    """True when this teacher has agreed to a seat in the seminar."""
    async with system_rls_session() as db:
        accepted = (
            await db.execute(
                select(MindmateSeminarMember.accepted).where(
                    MindmateSeminarMember.session_id == session_id,
                    MindmateSeminarMember.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
    return accepted is True


async def user_observes_seminar(session_id: str, user_id: int) -> bool:
    """True when this seat is 观摩学习 and must stay read-only.

    A room-code joiner may still be stored as ``none``. The roster already
    labels that invited seat 观摩学习, so the send check follows the label.
    """
    async with system_rls_session() as db:
        row = (
            await db.execute(
                select(MindmateSeminarMember.seminar_role, MindmateSeminarMember.invited).where(
                    MindmateSeminarMember.session_id == session_id,
                    MindmateSeminarMember.user_id == user_id,
                )
            )
        ).one_or_none()
    if row is None:
        return False
    role, invited = row
    return seminar_role_is_readonly(None if role is None else str(role), invited=bool(invited))


async def list_group_member_roles(session_id: str) -> dict[int, str]:
    """Return seminar_role keyed by user id for invited members."""
    async with system_rls_session() as db:
        rows = await db.execute(
            select(
                MindmateSeminarMember.user_id,
                MindmateSeminarMember.seminar_role,
                MindmateSeminarMember.invited,
            ).where(MindmateSeminarMember.session_id == session_id)
        )
        roles: dict[int, str] = {}
        for user_id, role, invited in rows.all():
            stored = None if role is None else str(role)
            roles[int(user_id)] = effective_seminar_role(stored, invited=bool(invited))
        return roles


async def seed_closed_group(
    session_id: str,
    owner_id: int,
    raw_ids: Sequence[int],
    roles_by_user: Mapping[int, str] | None = None,
    organization_id: int | None = None,
) -> list[int]:
    """Invite the owner and named colleagues. People already inside stay in the room."""
    wanted = normalize_group_member_ids(owner_id, raw_ids, MINDMATE_COLLAB_MAX_PARTICIPANTS)
    pending = await external_invite_ids(organization_id, wanted, owner_id)
    role_map = {int(key): normalize_seminar_role(value) for key, value in (roles_by_user or {}).items()}
    async with system_rls_session() as db:
        existing_rows = (
            (await db.execute(select(MindmateSeminarMember).where(MindmateSeminarMember.session_id == session_id)))
            .scalars()
            .all()
        )
        existing = {int(row.user_id): row for row in existing_rows}
        for row in existing_rows:
            if row.accepted:
                row.invited = True
        now = datetime.now(tz=UTC)
        inserted: list[int] = []
        for user_id in wanted:
            role = SEMINAR_ROLE_LEADER if user_id == int(owner_id) else role_map.get(user_id, SEMINAR_ROLE_OBSERVER)
            if user_id != int(owner_id) and role == SEMINAR_ROLE_LEADER:
                role = SEMINAR_ROLE_OBSERVER
            current = existing.get(user_id)
            if current is None:
                db.add(
                    MindmateSeminarMember(
                        session_id=session_id,
                        user_id=user_id,
                        joined_at=now,
                        seminar_role=role,
                        accepted=user_id not in pending,
                        invited=True,
                    )
                )
                inserted.append(user_id)
                continue
            current.invited = True
            if user_id == int(owner_id):
                continue
            if user_id not in role_map:
                continue
            if normalize_seminar_role(current.seminar_role) == SEMINAR_ROLE_LEADER:
                continue
            current.seminar_role = role
        await db.commit()
    await sync_seminar_brief_people(session_id)
    logger.info(
        "[MindmateSeminar] seeded members session=%s owner=%s invited=%s",
        session_id,
        owner_id,
        len(inserted),
    )
    return inserted


def _promote_invite_code_observer(row: MindmateSeminarMember) -> bool:
    """Room-code seats are 观摩学习. A stored ``none`` does not enforce that."""
    if (row.seminar_role or "").strip() != SEMINAR_ROLE_UNASSIGNED:
        return False
    row.seminar_role = SEMINAR_ROLE_OBSERVER
    return True


async def enroll_member_via_invite_code(session_id: str, user_id: int) -> str:
    """Admit a code holder onto a closed roster.

    Returns:
        ``accepted`` — already invited and accepted, or newly enrolled via code
        ``pending`` — already invited and still waiting to agree (phone/org invite)
        ``full`` — room is at capacity
    """
    target = int(user_id)
    if target <= 0:
        return "pending"
    outcome = "pending"
    changed = False
    async with system_rls_session() as db:
        rows = (
            (await db.execute(select(MindmateSeminarMember).where(MindmateSeminarMember.session_id == session_id)))
            .scalars()
            .all()
        )
        by_user = {int(row.user_id): row for row in rows}
        current = by_user.get(target)
        if current is not None:
            promoted = _promote_invite_code_observer(current)
            if current.accepted and current.invited:
                if promoted:
                    await db.commit()
                    changed = True
                outcome = "accepted"
            elif current.invited and not current.accepted:
                if promoted:
                    await db.commit()
                    changed = True
                outcome = "pending"
            else:
                current.invited = True
                current.accepted = True
                current.left_at = None
                await db.commit()
                changed = True
                outcome = "accepted"
                logger.info(
                    "[MindmateSeminar] invite-code activated existing seat session=%s user=%s",
                    session_id,
                    target,
                )
        else:
            invited_count = sum(1 for row in rows if row.invited)
            if invited_count >= MINDMATE_COLLAB_MAX_PARTICIPANTS:
                outcome = "full"
            else:
                db.add(
                    MindmateSeminarMember(
                        session_id=session_id,
                        user_id=target,
                        joined_at=datetime.now(tz=UTC),
                        seminar_role=SEMINAR_ROLE_OBSERVER,
                        accepted=True,
                        invited=True,
                    )
                )
                await db.commit()
                changed = True
                outcome = "accepted"
                logger.info(
                    "[MindmateSeminar] invite-code enrolled session=%s user=%s",
                    session_id,
                    target,
                )
    if changed:
        await sync_seminar_brief_people(session_id)
    return outcome


async def repair_seminar_leader_roles(session_id: str, owner_user_id: int) -> int:
    """Among existing members, ensure exactly one leader; return that user id.

    Does not insert rows into an empty (open) group.
    """
    changed = False
    leader_id = int(owner_user_id)
    async with system_rls_session() as db:
        rows = (
            (await db.execute(select(MindmateSeminarMember).where(MindmateSeminarMember.session_id == session_id)))
            .scalars()
            .all()
        )
        if not rows:
            return leader_id
        roles = {int(row.user_id): normalize_seminar_role(row.seminar_role) for row in rows}
        leader_id = resolve_seminar_leader_id(roles, owner_user_id)
        for row in rows:
            user_id = int(row.user_id)
            if user_id == leader_id:
                if normalize_seminar_role(row.seminar_role) != SEMINAR_ROLE_LEADER:
                    row.seminar_role = SEMINAR_ROLE_LEADER
                    changed = True
            elif normalize_seminar_role(row.seminar_role) == SEMINAR_ROLE_LEADER:
                row.seminar_role = SEMINAR_ROLE_OBSERVER
                changed = True
        if leader_id not in roles:
            # Owner missing from closed group — add them as leader.
            db.add(
                MindmateSeminarMember(
                    session_id=session_id,
                    user_id=int(leader_id),
                    joined_at=datetime.now(tz=UTC),
                    seminar_role=SEMINAR_ROLE_LEADER,
                )
            )
            changed = True
        if changed:
            await db.commit()
    if changed:
        await sync_seminar_brief_people(session_id)
    return int(leader_id)


async def _invite_existing_members(db: AsyncSession, session_id: str) -> None:
    """Keep colleagues who already entered when this room becomes a closed group."""
    rows = (
        (await db.execute(select(MindmateSeminarMember).where(MindmateSeminarMember.session_id == session_id)))
        .scalars()
        .all()
    )
    for row in rows:
        if row.accepted:
            row.invited = True


async def set_group_member_role(session_id: str, user_id: int, role: str) -> bool:
    """Update one member's seminar role, creating the membership row when needed."""
    normalized = normalize_seminar_role(role)
    if normalized == SEMINAR_ROLE_LEADER:
        return await transfer_seminar_leadership(session_id, user_id)
    target = int(user_id)
    async with system_rls_session() as db:
        row = (
            await db.execute(
                select(MindmateSeminarMember).where(
                    MindmateSeminarMember.session_id == session_id,
                    MindmateSeminarMember.user_id == target,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            await _invite_existing_members(db, session_id)
            db.add(
                MindmateSeminarMember(
                    session_id=session_id,
                    user_id=target,
                    joined_at=datetime.now(tz=UTC),
                    seminar_role=normalized,
                    invited=True,
                )
            )
            await db.commit()
            logger.info(
                "[MindmateSeminar] member role set session=%s user=%s role=%s",
                session_id,
                target,
                normalized,
            )
            return True
        if normalize_seminar_role(row.seminar_role) == SEMINAR_ROLE_LEADER:
            # Demote the current leader only via an explicit leadership transfer.
            return False
        row.seminar_role = normalized
        await db.commit()
    logger.info(
        "[MindmateSeminar] member role set session=%s user=%s role=%s",
        session_id,
        target,
        normalized,
    )
    return True


async def transfer_seminar_leadership(session_id: str, new_leader_id: int) -> bool:
    """Make new_leader_id the sole leader; demote any previous leaders to observer."""
    target = int(new_leader_id)
    async with system_rls_session() as db:
        rows = (
            (await db.execute(select(MindmateSeminarMember).where(MindmateSeminarMember.session_id == session_id)))
            .scalars()
            .all()
        )
        if not rows:
            return False
        by_user = {int(row.user_id): row for row in rows}
        if target not in by_user:
            await _invite_existing_members(db, session_id)
            db.add(
                MindmateSeminarMember(
                    session_id=session_id,
                    user_id=target,
                    joined_at=datetime.now(tz=UTC),
                    seminar_role=SEMINAR_ROLE_LEADER,
                    invited=True,
                )
            )
        else:
            by_user[target].seminar_role = SEMINAR_ROLE_LEADER
        for user_id, row in by_user.items():
            if user_id == target:
                continue
            if normalize_seminar_role(row.seminar_role) == SEMINAR_ROLE_LEADER:
                row.seminar_role = SEMINAR_ROLE_OBSERVER
        await db.commit()
    logger.info("[MindmateSeminar] leadership transferred session=%s leader=%s", session_id, target)
    return True


async def actor_is_seminar_leader(
    session_id: str,
    owner_user_id: int,
    actor_user_id: int,
) -> bool:
    """True when the actor currently holds the seminar leader role."""
    roles = await list_group_member_roles(session_id)
    if not roles:
        return int(actor_user_id) == int(owner_user_id)
    leader_id = await repair_seminar_leader_roles(session_id, owner_user_id)
    return int(leader_id) == int(actor_user_id)


async def remove_group_member(session_id: str, user_id: int) -> bool:
    """Remove one invited member. Returns False when nothing was deleted."""
    async with system_rls_session() as db:
        result = await db.execute(
            delete(MindmateSeminarMember).where(
                MindmateSeminarMember.session_id == session_id,
                MindmateSeminarMember.user_id == int(user_id),
            )
        )
        await db.commit()
        removed = result_rowcount(result) > 0
    if removed:
        logger.info("[MindmateSeminar] member removed session=%s user=%s", session_id, user_id)
    return removed


def pending_seminar_invites_statement(user_id: int) -> Select:
    """Pending invites for one teacher, joined from the membership row.

    The selected session, owner, and school tables can each join the others.
    SQLAlchemy needs the membership table as the explicit FROM.
    """
    return (
        select(
            MindmateSeminarSession.id,
            MindmateSeminarSession.title,
            MindmateSeminarSession.visibility,
            MindmateSeminarSession.brief_topic,
            MindmateSeminarSession.owner_user_id,
            User.name,
            Organization.display_name,
            Organization.name,
        )
        .select_from(MindmateSeminarMember)
        .join(
            MindmateSeminarSession,
            MindmateSeminarSession.id == MindmateSeminarMember.session_id,
        )
        .join(User, User.id == MindmateSeminarSession.owner_user_id)
        .outerjoin(Organization, Organization.id == MindmateSeminarSession.organization_id)
        .where(
            MindmateSeminarMember.user_id == int(user_id),
            MindmateSeminarMember.accepted.is_(False),
            MindmateSeminarSession.ended_at.is_(None),
        )
        .order_by(MindmateSeminarMember.joined_at.asc())
    )


async def list_pending_seminar_invites(user_id: int) -> list[dict[str, str | int]]:
    """Basic seminar info for invites this teacher has not answered."""
    async with system_rls_session() as db:
        rows = (await db.execute(pending_seminar_invites_statement(user_id))).all()
    invites: list[dict[str, str | int]] = []
    for session_id, title, visibility, topic, owner_id, owner_name, org_display, org_name in rows:
        invites.append(
            {
                "session_id": str(session_id),
                "title": (title or "").strip() or "MindMate Collab",
                "visibility": str(visibility or "organization"),
                "brief_topic": (topic or "").strip(),
                "from_name": (owner_name or "").strip() or "Teacher",
                "host_org": (org_display or org_name or "").strip(),
                "owner_user_id": int(owner_id),
            }
        )
    return invites


async def respond_seminar_invite(
    user_id: int,
    session_id: str,
    accept: bool,
) -> dict[str, str | int | bool] | None:
    """Agree or decline a pending invite. None when this user has no row."""
    async with system_rls_session() as db:
        row = (
            await db.execute(
                select(MindmateSeminarMember).where(
                    MindmateSeminarMember.session_id == session_id,
                    MindmateSeminarMember.user_id == int(user_id),
                )
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        if not accept:
            await db.execute(
                delete(MindmateSeminarMember).where(
                    MindmateSeminarMember.session_id == session_id,
                    MindmateSeminarMember.user_id == int(user_id),
                )
            )
            await db.commit()
            logger.info("[MindmateSeminar] invite declined session=%s user=%s", session_id, user_id)
            return {"accepted": False}
        session = (
            await db.execute(select(MindmateSeminarSession).where(MindmateSeminarSession.id == session_id))
        ).scalar_one_or_none()
        ended = session is None or session.ended_at is not None
        payload: dict[str, str | int | bool] = {"accepted": False, "ended": True}
        if session is not None and not ended:
            payload = {
                "accepted": True,
                "session_id": session.id,
                "code": session.code,
                "title": session.title,
                "visibility": session.visibility,
                "owner_user_id": int(session.owner_user_id),
            }
        row.accepted = True
        await db.commit()
        logger.info(
            "[MindmateSeminar] invite accepted session=%s user=%s ended=%s",
            session_id,
            user_id,
            bool(payload.get("ended")),
        )
        return payload
