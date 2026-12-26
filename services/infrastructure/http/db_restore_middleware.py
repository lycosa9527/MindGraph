"""
Pause HTTP database traffic while a live PostgreSQL restore is running.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from fastapi import Request
from starlette.responses import JSONResponse

from services.admin.db_restore_gate import is_db_restore_in_progress

_IMPORT_DUMP_PATH = "/api/auth/admin/database/import-dump"
_RESTORE_DETAIL = "Database restore is in progress"


def restore_request_allowed(path: str, method: str) -> bool:
    """Return True when this request may proceed during a restore."""
    if method == "OPTIONS":
        return True
    if method == "POST" and path == _IMPORT_DUMP_PATH:
        return True
    if path.startswith("/api") or path.startswith("/health"):
        return False
    return True


async def db_restore_gate_middleware(request: Request, call_next):
    """Return 503 for API and health traffic while restore holds the gate."""
    if not is_db_restore_in_progress():
        return await call_next(request)
    if restore_request_allowed(request.url.path, request.method):
        return await call_next(request)
    return JSONResponse(
        status_code=503,
        content={"detail": _RESTORE_DETAIL},
        headers={"Retry-After": "5"},
    )
