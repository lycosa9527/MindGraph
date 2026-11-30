"""School dashboard live seminar list and close.

GET /admin/stats/school/seminars
POST /admin/stats/school/seminars/{session_id}/close

School managers and super admins. The org is resolved before any seminar row
is read, and the close refuses a seminar that belongs to another school.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.messages import Language
from routers.auth.admin.school_scope import resolve_school_dashboard_org_id_scoped
from routers.auth.dependencies import (
    get_async_db_with_request_rls,
    get_language_dependency,
    require_panel_capability,
)
from services.features.mindmate_seminar.school_dashboard import (
    SchoolSeminarList,
    close_school_live_seminar,
    list_school_live_seminars,
)
from utils.auth.admin_panel_permissions import CAP_TAB_SCHOOL_DASHBOARD_SEMINARS_VIEW
from utils.auth.admin_scope import AdminScope

router = APIRouter()


@router.get("/admin/stats/school/seminars")
async def get_school_seminars(
    organization_id: Optional[int] = Query(None),
    scope: AdminScope = Depends(require_panel_capability(CAP_TAB_SCHOOL_DASHBOARD_SEMINARS_VIEW)),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
    lang: Language = Depends(get_language_dependency),
) -> SchoolSeminarList:
    """List live seminars for the selected school."""
    effective_org_id = await resolve_school_dashboard_org_id_scoped(scope, organization_id, db, lang)
    return await list_school_live_seminars(effective_org_id)


@router.post("/admin/stats/school/seminars/{session_id}/close")
async def post_close_school_seminar(
    session_id: str,
    organization_id: Optional[int] = Query(None),
    scope: AdminScope = Depends(require_panel_capability(CAP_TAB_SCHOOL_DASHBOARD_SEMINARS_VIEW)),
    db: AsyncSession = Depends(get_async_db_with_request_rls),
    lang: Language = Depends(get_language_dependency),
) -> dict[str, bool]:
    """End one live seminar that belongs to the selected school."""
    scope.assert_not_read_only(lang)
    effective_org_id = await resolve_school_dashboard_org_id_scoped(scope, organization_id, db, lang)
    closed = await close_school_live_seminar(session_id, int(scope.actor.id), effective_org_id)
    if not closed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Seminar not found",
        )
    return {"ok": True}
