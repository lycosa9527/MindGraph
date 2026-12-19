"""
MindGraph Authentication & Utility Routes
==========================================

FastAPI routes for authentication endpoints and utility functions.
Page rendering is handled by Vue SPA (v5.0.0+).

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Authentication"])


@router.get("/favicon.ico")
def favicon():
    """
    Serve favicon.ico

    Checks multiple locations:
    1. Vue SPA dist folder (frontend/dist/favicon.ico or .svg)
    2. Legacy static folder (static/favicon.svg)
    """
    vue_favicon_ico = Path("frontend/dist/favicon.ico")
    vue_favicon_svg = Path("frontend/dist/favicon.svg")
    legacy_favicon = Path("static/favicon.svg")

    if vue_favicon_ico.exists():
        return FileResponse(vue_favicon_ico, media_type="image/x-icon")
    if vue_favicon_svg.exists():
        return FileResponse(vue_favicon_svg, media_type="image/svg+xml")
    if legacy_favicon.exists():
        return FileResponse(legacy_favicon, media_type="image/svg+xml")

    raise HTTPException(status_code=404, detail="Favicon not found")


if os.getenv("UVICORN_WORKER_ID") is None or os.getenv("UVICORN_WORKER_ID") == "0":
    logger.debug("Authentication routes initialized: 1 route registered (/favicon.ico)")
