"""Carry a diagram spec and its owner back to the server that has that user.

Production can draw a PNG for a Bayi, test, or seminar turn and still not
have that person in its database. The reply then includes a handoff block
with the Dify user key and, when the key names one, the numeric user id.
Web MindMate, seminar, and MindBot each remove the block and save the spec
into that person's library.
"""

from __future__ import annotations

import base64
import json
import logging
import re
from typing import Any, Optional

from models.domain.auth import User
from services.diagram.assistant_markdown import (
    extract_generate_dingtalk_preview_url,
    extract_preview_unique_id,
)
from services.diagram.generation_library_save import SAVE_LIMIT_REACHED, try_save_diagram_to_library
from services.diagram.generation_skip_registry import (
    get_generation_preview_outcome,
    store_generation_preview_outcome,
)

logger = logging.getLogger(__name__)

_START = "MG_HOME_SAVE:"
_END = "MG_HOME_SAVE_END"
_BLOCK_RE = re.compile(r"\n*" + re.escape(_START) + r"([A-Za-z0-9+/=]+)\n" + re.escape(_END) + r"\n*")
_MAX_SPEC_JSON = 400_000
_MG_USER_ID_RE = re.compile(r"(?:^|_)mg_user_(\d+)$")


def user_id_from_dify_key(dify_user_key: str) -> Optional[int]:
    """Return the account id encoded in ``bayi_mg_user_7`` or ``mg_user_7``."""
    match = _MG_USER_ID_RE.search((dify_user_key or "").strip())
    if match is None:
        return None
    user_id = int(match.group(1))
    return user_id if user_id > 0 else None


def embed_home_library_handoff(
    text: str,
    *,
    dify_user_key: str,
    spec: Optional[dict[str, Any]],
    diagram_type: str,
    title: str,
    language: str,
) -> str:
    """Append a home-library handoff when this server could not save the diagram."""
    if not isinstance(spec, dict) or not spec:
        return text
    key = (dify_user_key or "").strip()[:256]
    payload: dict[str, Any] = {
        "dify_user_key": key,
        "diagram_type": (diagram_type or "mind_map").strip() or "mind_map",
        "title": (title or "Diagram").strip()[:200] or "Diagram",
        "language": (language or "zh").strip() or "zh",
        "spec": spec,
    }
    owner_id = user_id_from_dify_key(key)
    if owner_id is not None:
        payload["user_id"] = owner_id
    encoded_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(encoded_json) > _MAX_SPEC_JSON:
        logger.info("[HomeLibrary] handoff skipped, spec too large (%s bytes)", len(encoded_json))
        return text
    token = base64.b64encode(encoded_json.encode("utf-8")).decode("ascii")
    body = text.rstrip()
    return f"{body}\n{_START}{token}\n{_END}\n"


def take_home_library_handoff(text: str) -> tuple[str, Optional[dict[str, Any]]]:
    """Remove one handoff block. The payload is None when the block is absent or invalid."""
    match = _BLOCK_RE.search(text or "")
    if match is None:
        return text, None
    cleaned = _BLOCK_RE.sub("\n", text, count=1).strip()
    try:
        raw = base64.b64decode(match.group(1), validate=True)
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError):
        return cleaned, None
    if not isinstance(payload, dict) or not isinstance(payload.get("spec"), dict):
        return cleaned, None
    return cleaned, payload


def _drop_dangling_handoff(text: str) -> str:
    """Drop a block that never received its end marker."""
    start = text.find(_START)
    if start < 0:
        return text
    return text[:start].rstrip()


def strip_home_library_handoff(text: str) -> str:
    """Remove a complete or unfinished handoff block from visible reply text."""
    cleaned, _payload = take_home_library_handoff(text or "")
    if _START in cleaned:
        return _drop_dangling_handoff(cleaned)
    return cleaned


def _saved_markdown(source: str, diagram_id: str) -> str:
    url = extract_generate_dingtalk_preview_url(source)
    if not url:
        return source
    return f"![mg:{diagram_id}]({url})\n<!-- mg-diagram-id:{diagram_id} -->"


def _payload_user_id(payload: dict[str, Any]) -> Optional[int]:
    raw = payload.get("user_id")
    if isinstance(raw, int) and raw > 0:
        return raw
    if isinstance(raw, str) and raw.isdigit():
        parsed = int(raw)
        return parsed if parsed > 0 else None
    return None


def _actor_may_save(payload: dict[str, Any], actor_user_id: Optional[int]) -> bool:
    """A carried account id must be the person whose turn this is."""
    if actor_user_id is None or actor_user_id <= 0:
        return False
    owner_id = _payload_user_id(payload)
    if owner_id is None:
        return True
    return owner_id == actor_user_id


async def apply_home_library_handoff(
    text: str,
    user: Optional[User] = None,
    *,
    actor_user_id: Optional[int] = None,
    organization_id: Optional[int] = None,
) -> str:
    """Save a handed-off spec for the turn's user and drop the block from the reply."""
    if _START not in (text or ""):
        return text
    cleaned, payload = take_home_library_handoff(text)
    if payload is None:
        return _drop_dangling_handoff(cleaned)
    preview_id = extract_preview_unique_id(cleaned)
    if preview_id:
        existing = await get_generation_preview_outcome(preview_id)
        existing_id = ""
        if isinstance(existing, dict):
            raw_id = existing.get("diagram_id")
            if isinstance(raw_id, str):
                existing_id = raw_id.strip()
        if existing_id:
            return _saved_markdown(cleaned, existing_id)
    actor = actor_user_id
    org_id = organization_id
    if user is not None and hasattr(user, "id"):
        if actor is None:
            actor = int(user.id)
        if org_id is None:
            org_raw = getattr(user, "organization_id", None)
            org_id = int(org_raw) if org_raw is not None else None
    if not _actor_may_save(payload, actor):
        return cleaned
    spec = payload.get("spec")
    if not isinstance(spec, dict) or actor is None:
        return cleaned
    dify_key = payload.get("dify_user_key")
    saved_id = await try_save_diagram_to_library(
        int(actor),
        title=str(payload.get("title") or "Diagram"),
        diagram_type=str(payload.get("diagram_type") or "mind_map"),
        spec=spec,
        language=str(payload.get("language") or "zh"),
        organization_id=org_id,
        log_prefix="home_library_handoff",
        source_channel="mindmate",
        dify_user_key=dify_key if isinstance(dify_key, str) and dify_key.strip() else None,
    )
    stored_id = saved_id if saved_id and saved_id != SAVE_LIMIT_REACHED else None
    preview_id = extract_preview_unique_id(cleaned)
    if preview_id:
        await store_generation_preview_outcome(
            preview_id,
            reason="" if stored_id else "save_error",
            language=str(payload.get("language") or "zh"),
            diagram_id=stored_id,
            diagram_type=str(payload.get("diagram_type") or "mind_map"),
            title=str(payload.get("title") or "Diagram"),
            spec=spec,
            user_id=int(actor),
            organization_id=org_id,
        )
    if not stored_id:
        return cleaned
    logger.info("[HomeLibrary] saved user=%s diagram=%s", int(actor), stored_id)
    return _saved_markdown(cleaned, stored_id)


class HomeLibraryHandoffHold:
    """Hold reply text until a split handoff block has its end marker."""

    def __init__(self) -> None:
        self._pending = ""

    def reset(self) -> None:
        """Drop held text when Dify replaces the answer."""
        self._pending = ""

    def feed(self, piece: str) -> list[str]:
        """Return text that is safe to forward. Empty while a block is incomplete."""
        if not self._pending and _START not in piece:
            return [piece]
        self._pending += piece
        if _END not in self._pending:
            return []
        done = self._pending
        self._pending = ""
        return [done]

    def flush(self) -> str:
        """Return any held tail at the end of the stream."""
        text = self._pending
        self._pending = ""
        return text


async def apply_dify_history_home_handoffs(rows: object, user: Optional[User]) -> None:
    """File and hide handoff blocks stored in Dify conversation history."""
    if not isinstance(rows, list):
        return
    for row in rows:
        if not isinstance(row, dict):
            continue
        answer = row.get("answer")
        if isinstance(answer, str) and _START in answer:
            row["answer"] = await apply_home_library_handoff(answer, user)
