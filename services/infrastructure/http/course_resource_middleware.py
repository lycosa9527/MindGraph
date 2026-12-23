"""Dispatch course-site hosts away from the MindGraph SPA.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from fastapi import Request

from services.library.course_resource_serve import (
    course_host_passthrough_path,
    handle_course_host_request,
)
from utils.auth.course_resource_host import is_course_resource_host_header


async def course_resource_host_gate(request: Request, call_next):
    """Serve unpacked course files when Host is the dedicated course site."""
    host = request.headers.get("host") or ""
    if not is_course_resource_host_header(host):
        return await call_next(request)
    path = request.url.path or "/"
    if course_host_passthrough_path(path):
        return await call_next(request)
    return await handle_course_host_request(request)
