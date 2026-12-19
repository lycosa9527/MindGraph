"""School-host exchange for a WeChat callback that landed on www.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from services.auth.oauth.oauth_constants import AUTH_ERROR_EXCHANGE_FAILED, AUTH_ERROR_INVALID_STATE
from services.auth.oauth.oauth_post_login import issue_oauth_login_redirect
from services.auth.oauth.oauth_school_handoff import (
    consume_oauth_handoff_ticket,
    oauth_return_redirect,
    peek_oauth_handoff_ticket,
    request_matches_return_origin,
)
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS
from utils.db.rls_request import bind_system_bootstrap_rls_dependency

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/oauth", tags=["OAuth Login"])


@router.get("/handoff")
async def oauth_school_handoff(
    request: Request,
    ticket: Optional[str] = Query(None),
    _system_rls: None = Depends(bind_system_bootstrap_rls_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> RedirectResponse:
    """Set school-host cookies from a one-time ticket minted on the www callback."""
    pending = await peek_oauth_handoff_ticket(ticket or "")
    if pending is None or not request_matches_return_origin(request, str(pending["return_origin"])):
        logger.warning("OAuth school handoff rejected")
        return oauth_return_redirect(f"/auth?error={AUTH_ERROR_INVALID_STATE}", "")
    payload = await consume_oauth_handoff_ticket(ticket or "")
    if payload is None:
        logger.warning("OAuth school handoff rejected")
        return oauth_return_redirect(f"/auth?error={AUTH_ERROR_INVALID_STATE}", "")
    user = (await db.execute(select(User).where(User.id == int(payload["user_id"])))).scalar_one_or_none()
    if user is None:
        return oauth_return_redirect(f"/auth?error={AUTH_ERROR_INVALID_STATE}", "")
    try:
        redirect = await issue_oauth_login_redirect(
            user,
            request,
            db,
            method=str(payload["method"]),
        )
        await db.commit()
        return redirect
    except DATABASE_ERRORS + BACKGROUND_INFRA_ERRORS as exc:
        await db.rollback()
        logger.error("OAuth school handoff failed: %s", exc, exc_info=True)
        return oauth_return_redirect(f"/auth?error={AUTH_ERROR_EXCHANGE_FAILED}", "")
