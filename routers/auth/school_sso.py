"""Public school SSO portal endpoints."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from services.auth.school_sso.cookie import SCHOOL_SSO_COOKIE_NAME, clear_school_sso_cookie, read_school_sso_cookie
from services.auth.school_sso.portal import school_sso_portal_payload
from services.auth.school_sso.session import issue_school_sso_session, resume_school_sso_user
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS
from utils.auth.auth_resolution import AUTH_CONTEXT_USER_ATTR
from utils.auth.tokens import read_device_cookie

logger = logging.getLogger(__name__)

router = APIRouter()
_RESUME_ERRORS = (*BACKGROUND_INFRA_ERRORS, *DATABASE_ERRORS)


@router.get("/school-sso/schools")
async def list_school_sso_portal(request: Request):
    """School names, login entries, callback URLs, and 加入我们 fields for 校外登录."""
    return await school_sso_portal_payload(str(request.base_url))


@router.post("/school-sso/resume")
async def resume_school_sso(request: Request) -> JSONResponse:
    """
    Re-open a session from the school resume cookie.

    The first successful school login stores ``mg_school_sso``. A later visit to
    ``/auth`` can restore login without another school authorization.
    """
    existing = getattr(request.state, AUTH_CONTEXT_USER_ATTR, None)
    if existing is not None:
        return JSONResponse({"resumed": False, "authenticated": True})

    signed_out = JSONResponse({"resumed": False, "authenticated": False})
    if not request.cookies.get(SCHOOL_SSO_COOKIE_NAME):
        return signed_out
    parsed = read_school_sso_cookie(request)
    device_id = read_device_cookie(request)
    if parsed is None or (device_id and device_id != parsed.device_id):
        clear_school_sso_cookie(signed_out, request)
        return signed_out
    try:
        user = await resume_school_sso_user(parsed)
        if user is None:
            clear_school_sso_cookie(signed_out, request)
            return signed_out
        response = JSONResponse({"resumed": True, "authenticated": True, "school": parsed.school})
        await issue_school_sso_session(response, request, user, parsed.school, resume_device=parsed.device_id)
    except _RESUME_ERRORS as exc:
        logger.warning("School SSO resume failed: %s", exc)
        signed_out.status_code = 503
        return signed_out
    return response
