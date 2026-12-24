"""Library helpers for WorkBuddy MCP tools.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional

from config.settings import config
from services.learning_space.blank_spec import blank_spec_for_type, normalize_ls_diagram_type
from services.workbuddy.handoff import mint_workbuddy_open_url
from services.workbuddy.http import rest_error, rest_json

logger = logging.getLogger(__name__)

_SHARE_TOKEN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_COURSE_SHARE_TOKEN = re.compile(r"^[A-Za-z0-9_-]{16,48}$")
_VALID_TYPES = frozenset(
    {
        "circle_map",
        "bubble_map",
        "double_bubble_map",
        "tree_map",
        "brace_map",
        "flow_map",
        "multi_flow_map",
        "bridge_map",
        "mind_map",
        "mindmap",
        "concept_map",
    }
)


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


def sanitize_share_token(raw: str) -> Optional[str]:
    """Return a share-link token from a raw token, /l/ path, or full URL."""
    cleaned = (raw or "").strip()
    if "/l/" in cleaned:
        cleaned = cleaned.rsplit("/l/", 1)[-1]
    cleaned = cleaned.split("?", 1)[0].split("#", 1)[0].strip().strip("/")
    if _SHARE_TOKEN.fullmatch(cleaned):
        return cleaned
    return None


def sanitize_course_share_token(raw: str) -> Optional[str]:
    """Return a course share token from a raw token, /c/ path, or full URL."""
    cleaned = (raw or "").strip()
    if "/c/" in cleaned:
        cleaned = cleaned.rsplit("/c/", 1)[-1]
    cleaned = cleaned.split("?", 1)[0].split("#", 1)[0].strip().strip("/")
    if _COURSE_SHARE_TOKEN.fullmatch(cleaned):
        return cleaned
    return None


def normalize_diagram_type(raw: str) -> Optional[str]:
    """Return a native canvas type, or None."""
    cleaned = (raw or "").strip()
    if cleaned not in _VALID_TYPES:
        return None
    if cleaned == "mindmap":
        return "mind_map"
    return cleaned


async def list_all_diagrams(headers: dict[str, str]) -> tuple[int, list[dict[str, Any]]]:
    """Page through GET /api/diagrams."""
    rows: list[dict[str, Any]] = []
    page = 1
    while page <= 40:
        status, payload = await rest_json(
            "GET",
            "/api/diagrams",
            headers,
            params={"page": page, "page_size": 50},
        )
        if status >= 400 or not isinstance(payload, dict):
            logger.warning("[WorkBuddy] list diagrams failed status=%s page=%s", status, page)
            return status, rows
        batch = payload.get("diagrams")
        if isinstance(batch, list):
            rows.extend(item for item in batch if isinstance(item, dict))
        if not payload.get("has_more"):
            break
        page += 1
    return 200, rows


def match_diagrams_by_title(rows: list[dict[str, Any]], title: str) -> list[dict[str, Any]]:
    """Case-insensitive title contains match."""
    needle = title.strip().lower()
    if not needle:
        return []
    exact = [row for row in rows if str(row.get("title") or "").strip().lower() == needle]
    if exact:
        return exact
    return [row for row in rows if needle in str(row.get("title") or "").strip().lower()]


async def resolve_diagram(
    headers: dict[str, str],
    *,
    diagram_id: str = "",
    title: str = "",
) -> tuple[Optional[dict[str, Any]], str]:
    """Resolve one diagram by id or spoken title."""
    cleaned_id = diagram_id.strip()
    if cleaned_id:
        status, payload = await rest_json("GET", f"/api/diagrams/{cleaned_id}", headers)
        if status >= 400 or not isinstance(payload, dict):
            logger.warning("[WorkBuddy] resolve diagram id=%s status=%s", cleaned_id, status)
            return None, rest_error(status, payload)
        return payload, ""
    cleaned_title = title.strip()
    if not cleaned_title:
        return None, _json({"ok": False, "error": "need_id_or_title"})
    status, rows = await list_all_diagrams(headers)
    if status >= 400:
        return None, rest_error(status, rows)
    matches = match_diagrams_by_title(rows, cleaned_title)
    if not matches:
        return None, _json({"ok": False, "error": "not_found", "title": cleaned_title})
    if len(matches) > 1:
        return None, _json(
            {
                "ok": False,
                "error": "ambiguous_title",
                "matches": [
                    {
                        "id": row.get("id"),
                        "title": row.get("title"),
                        "diagram_type": row.get("diagram_type"),
                    }
                    for row in matches[:8]
                ],
            }
        )
    diagram_id_found = str(matches[0].get("id") or "")
    status, payload = await rest_json("GET", f"/api/diagrams/{diagram_id_found}", headers)
    if status >= 400 or not isinstance(payload, dict):
        logger.warning("[WorkBuddy] resolve diagram id=%s status=%s", diagram_id_found, status)
        return None, rest_error(status, payload)
    return payload, ""


async def open_url_for_diagram(user_id: int, diagram_id: str, diagram_type: str) -> Optional[str]:
    """Handoff URL that lands on the saved canvas."""
    next_path = f"/canvas?diagramId={diagram_id}&type={diagram_type}"
    return await mint_workbuddy_open_url(user_id, next_path)


async def create_blank_diagram(
    headers: dict[str, str],
    *,
    title: str,
    diagram_type: str,
    language: str,
) -> tuple[Optional[dict[str, Any]], str]:
    """Save a blank native template and return the library row."""
    dtype = normalize_diagram_type(diagram_type) or "mind_map"
    if dtype == "concept_map" and not config.FEATURE_CONCEPT_MAP:
        return None, "Feature is disabled"
    spec = blank_spec_for_type(title, normalize_ls_diagram_type(dtype))
    body = {
        "title": title.strip() or "未命名",
        "diagram_type": dtype,
        "spec": spec,
        "language": language if language in {"zh", "en"} else "zh",
        "source_channel": "mindgraph",
    }
    status, payload = await rest_json("POST", "/api/diagrams", headers, json_body=body)
    if status >= 400 or not isinstance(payload, dict):
        logger.warning("[WorkBuddy] create diagram failed status=%s type=%s", status, dtype)
        return None, rest_error(status, payload)
    logger.info("[WorkBuddy] created diagram id=%s type=%s", payload.get("id"), dtype)
    return payload, ""
