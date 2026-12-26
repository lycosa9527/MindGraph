"""Parse WorkBuddy MCP JSON tool payloads.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def parse_tool_payload(raw: str) -> dict[str, Any]:
    """Parse a WorkBuddy tool JSON object, or a structured error."""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("[WorkBuddy] non-JSON tool payload")
        return {"ok": False, "error": "invalid_json"}
    if isinstance(parsed, dict):
        return parsed
    logger.warning("[WorkBuddy] tool payload was not an object")
    return {"ok": False, "error": "invalid_json"}
