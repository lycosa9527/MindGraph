"""Public school SSO portal endpoints."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from services.auth.school_sso.cookie import read_school_sso_cookie
from services.auth.school_sso.portal import school_sso_portal_payload
from services.auth.school_sso.session import issue_school_sso_session, resume_school_sso_user
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.auth.auth_resolution import AUTH_CONTEXT_USER_ATTR

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/school-sso/schools")
async def list_school_sso_portal(request: Request):
    """School names, login entries, callback URLs, and 加入我们 fields for 校外登录."""
    return await school_sso_portal_payload(str(request.base_url))


@router.get("/school-sso/resume")
async def resume_school_sso(request: Request):
    """
    Re-open a session from the school resume cookie.

    The first successful school login stores ``mg_school_sso``. A later visit to
    ``/auth`` can restore login without another school authorization.
    """
    existing = getattr(request.state, AUTH_CONTEXT_USER_ATTR, None)
    if existing is not None:
        return {"resumed": False, "authenticated": True}

    parsed = read_school_sso_cookie(request)
    if parsed is None:
        return {"resumed": False, "authenticated": False}

    user_id, school = parsed
    try:
        user = await resume_school_sso_user(user_id)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("School SSO resume lookup failed: %s", exc)
        return JSONResponse({"resumed": False, "authenticated": False}, status_code=200)
    if user is None:
        response = JSONResponse({"resumed": False, "authenticated": False})
        return response

    response = JSONResponse({"resumed": True, "authenticated": True, "school": school})
    try:
        await issue_school_sso_session(response, request, user, school)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.warning("School SSO resume session failed: %s", exc)
        return JSONResponse({"resumed": False, "authenticated": False}, status_code=200)
    return response
