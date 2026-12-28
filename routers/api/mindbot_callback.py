"""
DingTalk HTTP webhook callback endpoints for MindBot.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Path, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.mindbot_config import OrganizationMindbotConfig
from repositories.mindbot_repo import MindbotConfigRepository
from routers.api.mindbot_helpers import _dict_from_dingtalk_raw_body, _require_mindbot_feature
from services.mindbot.errors import MindbotErrorCode, mindbot_error_headers
from services.mindbot.integrations.dingtalk.inbound_log import (
    debug_callback_failure_logging_enabled,
    log_dingtalk_inbound,
)
from services.mindbot.integrations.dingtalk.platform_event import (
    dingtalk_platform_event_response,
    is_dingtalk_platform_event_request,
)
from services.mindbot.pipeline.callback import (
    mindbot_accept_ack_headers,
    schedule_dingtalk_pipeline_background,
)
from services.mindbot.pipeline.callback_validate import validate_callback_fast
from services.mindbot.platforms.dingtalk.auth.verify import extract_dingtalk_robot_auth_headers
from services.mindbot.telemetry.metrics import mindbot_metrics
from utils.db.rls_context import RlsContext, apply_rls_context_async
from utils.db.rls_request import (
    bind_mindbot_callback_rls,
    bind_mindbot_callback_rls_from_path_dependency,
)

router = APIRouter()


async def _dingtalk_robot_message_response_after_config(
    *,
    cfg: OrganizationMindbotConfig,
    body: dict[str, Any],
    raw: bytes,
    debug_route_label: str,
    request: Request,
) -> Response:
    """Validate, schedule background pipeline, return 200 ACCEPTED or early error."""
    ts, sg = extract_dingtalk_robot_auth_headers(request.headers)
    dbg = debug_callback_failure_logging_enabled()
    ok, early, ctx = await validate_callback_fast(
        timestamp_header=ts,
        sign_header=sg,
        body=body,
        cfg=cfg,
        debug_route_label=debug_route_label,
        debug_raw_body=raw if dbg else None,
        debug_request_headers=dict(request.headers) if dbg else None,
    )
    if not ok:
        if early is None:
            resp = Response(
                status_code=500,
                headers=mindbot_error_headers(MindbotErrorCode.DIFY_FAILED),
            )
            mindbot_metrics.record_from_headers(dict(resp.headers))
            return resp
        code, resp_headers = early
        mindbot_metrics.record_from_headers(resp_headers)
        return Response(status_code=code, headers=resp_headers)
    if ctx is None:
        resp = Response(
            status_code=500,
            headers=mindbot_error_headers(MindbotErrorCode.DIFY_FAILED),
        )
        mindbot_metrics.record_from_headers(dict(resp.headers))
        return resp
    schedule_dingtalk_pipeline_background(ctx)
    ack_headers = mindbot_accept_ack_headers(cfg)
    mindbot_metrics.record_from_headers(ack_headers)
    return Response(status_code=200, headers=ack_headers)


@router.get("/dingtalk/callback")
async def dingtalk_callback_shared_get(request: Request) -> Response:
    """Keep the shared connectivity check used by existing DingTalk installations."""
    _require_mindbot_feature()
    log_dingtalk_inbound(request, b"", "shared_get")
    return Response(status_code=200, headers=mindbot_error_headers(MindbotErrorCode.OK))


@router.post("/dingtalk/callback")
async def dingtalk_callback_shared(request: Request) -> Response:
    """Acknowledge probes only. Never select a school from a message's robotCode."""
    _require_mindbot_feature()
    raw = await request.body()
    body = _dict_from_dingtalk_raw_body(raw)
    log_dingtalk_inbound(request, raw, "shared", parsed_body=body)
    timestamp, signature = extract_dingtalk_robot_auth_headers(request.headers)
    status_code = 200
    if is_dingtalk_platform_event_request(request, body):
        status_code = 400
        code = MindbotErrorCode.EVENT_USE_PER_ORG_URL
    elif body or timestamp or signature:
        code = MindbotErrorCode.PATH_CALLBACK_REQUIRED
    else:
        code = MindbotErrorCode.OK
    headers = mindbot_error_headers(code)
    mindbot_metrics.record_from_headers(headers)
    return Response(status_code=status_code, headers=headers)


@router.get("/dingtalk/callback/t/{public_callback_token}")
async def dingtalk_callback_by_token_get(
    request: Request,
    public_callback_token: str = Path(..., min_length=8, max_length=64),
) -> Response:
    """GET reachability for opaque per-school URL (no numeric organization id in path)."""
    _require_mindbot_feature()
    token = public_callback_token.strip()
    log_dingtalk_inbound(request, b"", f"token_{token[:8]}_get")
    return Response(
        status_code=200,
        headers=mindbot_error_headers(MindbotErrorCode.OK),
    )


@router.post("/dingtalk/callback/t/{public_callback_token}")
async def dingtalk_callback_by_token(
    request: Request,
    _mindbot_rls: None = Depends(bind_mindbot_callback_rls_from_path_dependency),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    public_callback_token: str = Path(..., min_length=8, max_length=64),
) -> Response:
    """Per-school URL: resolve tenant by secret token in path (HTTP receive mode)."""
    _require_mindbot_feature()
    token = public_callback_token.strip()
    await apply_rls_context_async(
        db,
        RlsContext.for_mindbot_service(organization_id=0, callback_token=token),
    )
    raw = await request.body()
    body = _dict_from_dingtalk_raw_body(raw)
    route_label = f"token_{token[:8]}"
    log_dingtalk_inbound(request, raw, route_label, parsed_body=body)
    repo = MindbotConfigRepository(db)
    if is_dingtalk_platform_event_request(request, body):
        # Platform lifecycle events use the non-enabled variant intentionally:
        # DingTalk requires a 200 response even when the bot is disabled so the
        # event-subscription contract remains valid.
        cfg_any = await repo.get_by_public_callback_token(token)
        if cfg_any is None:
            resp = Response(
                status_code=404,
                headers=mindbot_error_headers(MindbotErrorCode.CONFIG_NOT_FOUND),
            )
            mindbot_metrics.record_from_headers(dict(resp.headers))
            return resp
        resp = dingtalk_platform_event_response(request, body, cfg_any)
        mindbot_metrics.record_from_headers(dict(resp.headers))
        return resp
    cfg = await repo.get_enabled_by_public_callback_token(token)
    if cfg is not None:
        ctx = RlsContext.for_mindbot_service(
            organization_id=int(cfg.organization_id),
            callback_token=token,
        )
        bind_mindbot_callback_rls(
            request,
            organization_id=int(cfg.organization_id),
            callback_token=token,
        )
        await apply_rls_context_async(db, ctx)
    if cfg is None:
        resp = Response(
            status_code=404,
            headers=mindbot_error_headers(MindbotErrorCode.CONFIG_NOT_FOUND),
        )
        mindbot_metrics.record_from_headers(dict(resp.headers))
        return resp
    return await _dingtalk_robot_message_response_after_config(
        cfg=cfg,
        body=body,
        raw=raw,
        debug_route_label=route_label,
        request=request,
    )
