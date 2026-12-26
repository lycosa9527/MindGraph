"""
Workshop authorization and visibility helpers.

These are shared across ``workshop_service`` and ``workshop_status_ops``
to avoid circular imports.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User
from models.domain.diagrams import Diagram
from services.auth.expert_school_binding import user_is_bound_to_org
from utils.auth.role_constants import SCHOOL_ADMIN_ROLES, SUPERADMIN_ROLES
from utils.auth.roles import is_bound_school_account

ONLINE_COLLAB_VISIBILITY_ORGANIZATION = "organization"
ONLINE_COLLAB_VISIBILITY_NETWORK = "network"
ONLINE_COLLAB_VISIBILITY_PRIVATE = "private"


def diagram_online_collab_visibility(diagram: Diagram) -> str:
    """Effective visibility: None/unknown defaults to private."""
    vis = getattr(diagram, "workshop_visibility", None)
    if vis == ONLINE_COLLAB_VISIBILITY_ORGANIZATION:
        return ONLINE_COLLAB_VISIBILITY_ORGANIZATION
    if vis == ONLINE_COLLAB_VISIBILITY_NETWORK:
        return ONLINE_COLLAB_VISIBILITY_NETWORK
    return ONLINE_COLLAB_VISIBILITY_PRIVATE


async def user_may_join_diagram_online_collab(
    db: AsyncSession,
    diagram: Diagram,
    joiner_id: int,
) -> bool:
    """
    Owner always joins. Admins may join. Same-organization as diagram owner may join.

    When the diagram owner has no organization (e.g. admin/superuser host),
    any authenticated org member may join an organization-visibility session.

    Uses a single IN query to fetch both joiner and owner user rows and
    projects only the columns we need (role, organization_id). This replaces
    two serial SELECT * round-trips with one column-projected SELECT.
    """
    if diagram.user_id == joiner_id:
        return True
    vis = diagram_online_collab_visibility(diagram)
    if vis == ONLINE_COLLAB_VISIBILITY_PRIVATE:
        return False
    owner_id = diagram.user_id
    ids = {joiner_id, owner_id}
    result = await db.execute(select(User.id, User.role, User.organization_id).where(User.id.in_(ids)))
    rows = result.all()
    joiner_row = None
    owner_row = None
    for row in rows:
        if row.id == joiner_id:
            joiner_row = row
        if row.id == owner_id:
            owner_row = row
    if joiner_row is None or owner_row is None:
        return False
    if joiner_row.role in (*SUPERADMIN_ROLES, *SCHOOL_ADMIN_ROLES):
        return True
    org_joiner = joiner_row.organization_id
    org_owner = owner_row.organization_id
    if org_joiner is not None and org_owner is not None and org_joiner == org_owner:
        return True
    if org_owner is None and org_joiner is not None and vis == ONLINE_COLLAB_VISIBILITY_ORGANIZATION:
        return True
    if await _bound_expert_shares_school(db, joiner_row, owner_row):
        return True
    return False


async def _bound_expert_shares_school(db: AsyncSession, joiner_row: Any, owner_row: Any) -> bool:
    """A bound expert may join the other person's school session."""
    joiner_expert = is_bound_school_account(joiner_row)
    owner_expert = is_bound_school_account(owner_row)
    if not joiner_expert and not owner_expert:
        return False
    if joiner_expert and owner_row.organization_id is not None:
        if await user_is_bound_to_org(db, int(joiner_row.id), int(owner_row.organization_id)):
            return True
    if owner_expert and joiner_row.organization_id is not None:
        return await user_is_bound_to_org(db, int(owner_row.id), int(joiner_row.organization_id))
    return False


async def viewer_may_see_online_collab_code(
    db: AsyncSession,
    diagram: Diagram,
    viewer_id: int,
) -> bool:
    """
    Who may receive the join code via GET workshop/status.
    Owner always; organization sessions: same rules as join; network: owner only.
    """
    if diagram.user_id == viewer_id:
        return True
    vis = diagram_online_collab_visibility(diagram)
    if vis == ONLINE_COLLAB_VISIBILITY_NETWORK:
        return False
    return await user_may_join_diagram_online_collab(db, diagram, viewer_id)
