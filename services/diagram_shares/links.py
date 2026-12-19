"""
Create, open, and update dedicated diagram share links.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import secrets
from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import OrganizationExpertBinding, User
from models.domain.diagram_share_links import DiagramShareLink
from models.domain.diagram_shares import DiagramShare
from models.domain.diagrams import Diagram
from services.diagram_shares.access import current_grantee_ids
from services.diagram_shares.link_rules import (
    TOKEN_ALPHABET,
    TOKEN_LEN,
    link_grants_edit,
    link_open_allowed,
    normalize_share_permission,
    share_link_token_ok,
)
from services.utils.error_types import DATABASE_ERRORS
from utils.db.session_open import system_rls_session, user_rls_session

logger = logging.getLogger(__name__)

_TOKEN_ATTEMPTS = 8


def _display_name(user: User) -> str:
    name = (getattr(user, "name", None) or "").strip()
    if name:
        return name[:80]
    return f"User {user.id}"


def _new_token() -> str:
    return "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(TOKEN_LEN))


async def _names_for(user_ids: set[int]) -> dict[int, str]:
    if not user_ids:
        return {}
    async with system_rls_session() as db:
        people = await db.execute(select(User).where(User.id.in_(user_ids)))
        return {int(person.id): _display_name(person) for person in people.scalars().all()}


async def _same_org(db: AsyncSession, opener: User, owner: User) -> bool:
    opener_org = getattr(opener, "organization_id", None)
    owner_org = getattr(owner, "organization_id", None)
    if opener_org is not None and owner_org is not None and int(opener_org) == int(owner_org):
        return True
    if owner_org is None:
        return False
    bound = await db.execute(
        select(OrganizationExpertBinding.user_id).where(
            OrganizationExpertBinding.organization_id == int(owner_org),
            OrganizationExpertBinding.user_id == int(opener.id),
        )
    )
    return bound.scalar_one_or_none() is not None


async def ensure_share_link(owner: User, diagram_id: str) -> tuple[Optional[dict[str, Any]], str]:
    """Return the owner's share-link payload, creating the token when missing."""
    granted = await current_grantee_ids(owner, diagram_id)
    if granted is None:
        return None, "missing"
    async with user_rls_session(int(owner.id), getattr(owner, "organization_id", None)) as db:
        try:
            existing = await db.execute(select(DiagramShareLink).where(DiagramShareLink.diagram_id == diagram_id))
            row = existing.scalar_one_or_none()
            if row is None:
                row = await _insert_link(db, owner, diagram_id)
                if row is None:
                    return None, "failed"
            payload = await _owner_payload(db, owner, diagram_id, row)
            await db.commit()
            return payload, ""
        except DATABASE_ERRORS as exc:
            await db.rollback()
            logger.warning("[DiagramShareLink] ensure failed diagram=%s: %s", diagram_id, exc)
            return None, "failed"


async def _insert_link(db: AsyncSession, owner: User, diagram_id: str) -> Optional[DiagramShareLink]:
    for _ in range(_TOKEN_ATTEMPTS):
        row = DiagramShareLink(
            diagram_id=diagram_id,
            token=_new_token(),
            permission="specified",
            created_by_user_id=int(owner.id),
        )
        try:
            async with db.begin_nested():
                db.add(row)
                await db.flush()
            return row
        except IntegrityError:
            existing = await db.execute(select(DiagramShareLink).where(DiagramShareLink.diagram_id == diagram_id))
            found = existing.scalar_one_or_none()
            if found is not None:
                return found
    return None


async def _owner_payload(
    db: AsyncSession,
    owner: User,
    diagram_id: str,
    link: DiagramShareLink,
) -> dict[str, Any]:
    grants = await db.execute(select(DiagramShare).where(DiagramShare.diagram_id == diagram_id))
    rows = list(grants.scalars().all())
    user_ids = {int(row.grantee_user_id) for row in rows}
    names = await _names_for(user_ids)
    collaborators = [
        {
            "id": int(row.grantee_user_id),
            "name": names.get(int(row.grantee_user_id), f"User {row.grantee_user_id}"),
            "can_edit": bool(row.can_edit),
            "via_link": bool(row.via_link),
        }
        for row in rows
    ]
    collaborators.sort(key=lambda item: str(item["name"]))
    return {
        "token": link.token,
        "permission": link.permission,
        "path": f"/l/{link.token}",
        "owner": {"id": int(owner.id), "name": _display_name(owner)},
        "collaborators": collaborators,
    }


async def set_share_link_permission(
    owner: User,
    diagram_id: str,
    permission: str,
) -> tuple[bool, str, Optional[dict[str, Any]]]:
    """Change who may open the link. Switching to specified drops link-only grants."""
    cleaned = normalize_share_permission(permission)
    if not cleaned:
        return False, "invalid", None
    _payload, error = await ensure_share_link(owner, diagram_id)
    if error:
        return False, error, None
    async with user_rls_session(int(owner.id), getattr(owner, "organization_id", None)) as db:
        try:
            result = await db.execute(select(DiagramShareLink).where(DiagramShareLink.diagram_id == diagram_id))
            row = result.scalar_one_or_none()
            if row is None:
                return False, "missing", None
            row.permission = cleaned
            if cleaned == "specified":
                await db.execute(
                    delete(DiagramShare).where(
                        DiagramShare.diagram_id == diagram_id,
                        DiagramShare.via_link.is_(True),
                    )
                )
            elif cleaned in {"org_view", "org_edit", "anyone_view", "anyone_edit"}:
                grants = await db.execute(
                    select(DiagramShare).where(
                        DiagramShare.diagram_id == diagram_id,
                        DiagramShare.via_link.is_(True),
                    )
                )
                can_edit = link_grants_edit(cleaned)
                for grant in grants.scalars().all():
                    grant.can_edit = can_edit
            await db.commit()
            payload = await _owner_payload(db, owner, diagram_id, row)
            return True, "", payload
        except DATABASE_ERRORS as exc:
            await db.rollback()
            logger.warning("[DiagramShareLink] permission failed diagram=%s: %s", diagram_id, exc)
            return False, "failed", None


async def set_collaborator_edit(owner: User, diagram_id: str, user_id: int, can_edit: bool) -> tuple[bool, str]:
    """Set whether one recipient may edit."""
    granted = await current_grantee_ids(owner, diagram_id)
    if granted is None:
        return False, "missing"
    if int(user_id) not in granted:
        return False, "missing"
    async with user_rls_session(int(owner.id), getattr(owner, "organization_id", None)) as db:
        try:
            result = await db.execute(
                select(DiagramShare).where(
                    DiagramShare.diagram_id == diagram_id,
                    DiagramShare.grantee_user_id == int(user_id),
                )
            )
            row = result.scalar_one_or_none()
            if row is None:
                return False, "missing"
            row.can_edit = bool(can_edit)
            row.via_link = False
            await db.commit()
            return True, ""
        except DATABASE_ERRORS as exc:
            await db.rollback()
            logger.warning("[DiagramShareLink] edit flag failed diagram=%s: %s", diagram_id, exc)
            return False, "failed"


async def open_share_link(opener: User, token: str) -> tuple[Optional[str], str]:
    """Resolve a token for this user and grant library access when the link allows it."""
    cleaned = (token or "").strip()
    if not share_link_token_ok(cleaned):
        return None, "missing"
    async with system_rls_session() as db:
        try:
            link_result = await db.execute(select(DiagramShareLink).where(DiagramShareLink.token == cleaned))
            link = link_result.scalar_one_or_none()
            if link is None:
                return None, "missing"
            diagram_result = await db.execute(
                select(Diagram).where(Diagram.id == link.diagram_id, Diagram.is_deleted.is_(False))
            )
            diagram = diagram_result.scalar_one_or_none()
            if diagram is None:
                return None, "missing"
            owner_result = await db.execute(select(User).where(User.id == diagram.user_id))
            owner = owner_result.scalar_one_or_none()
            if owner is None:
                return None, "missing"
            grant_result = await db.execute(
                select(DiagramShare).where(
                    DiagramShare.diagram_id == diagram.id,
                    DiagramShare.grantee_user_id == int(opener.id),
                )
            )
            grant = grant_result.scalar_one_or_none()
            is_owner = int(diagram.user_id) == int(opener.id)
            allowed = link_open_allowed(
                link.permission,
                is_owner=is_owner,
                already_granted=grant is not None,
                same_org=await _same_org(db, opener, owner),
            )
            if not allowed:
                return None, "forbidden"
            if not is_owner and grant is None:
                try:
                    async with db.begin_nested():
                        db.add(
                            DiagramShare(
                                diagram_id=diagram.id,
                                grantee_user_id=int(opener.id),
                                shared_by_user_id=int(owner.id),
                                can_edit=link_grants_edit(link.permission),
                                via_link=True,
                            )
                        )
                        await db.flush()
                    await db.commit()
                except IntegrityError:
                    await db.rollback()
            return str(diagram.id), ""
        except DATABASE_ERRORS as exc:
            await db.rollback()
            logger.warning("[DiagramShareLink] open failed token=%s: %s", cleaned, exc)
            return None, "failed"
