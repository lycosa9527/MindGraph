"""
FastAPI endpoint for Novak concept-map conversational incremental edits.

Exposes ``POST /api/novak-concept-map/chat-edit`` for the canvas 「对话式修改」 panel
to add/delete/rename concept nodes, links, linking phrases, and expand 3 mutually
interrelated, theme-aligned concepts around a target or selected node.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from agents.novak_concept_map.chat_editor import run_novak_chat_edit
from config.database import get_async_db
from config.settings import config
from models.domain.auth import User
from services.infrastructure.http.error_handler import LLMServiceError
from services.infrastructure.http.llm_http_errors import (
    is_passthrough_llm_error,
    raise_http_for_llm_error,
)
from services.learning_space.ai_gate import assert_student_ai_capability
from services.utils.error_types import LLM_CALL_FAILURES
from utils.auth import get_current_user_or_api_key

from .diagram_generation import assert_collab_blocks_canvas_ai
from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

logger = logging.getLogger(__name__)

router = APIRouter(tags=["api"])

_MAX_NODES_FOR_CHAT_EDIT = 500


class ChatHistoryTurn(BaseModel):
    """Compact conversation turn passed from the one-sentence panel."""

    role: str = Field(default="user", max_length=20)
    content: str = Field(default="", max_length=600)


class NovakConceptMapChatEditRequest(BaseModel):
    """Payload for one conversational edit turn over a Novak concept map."""

    instruction: str = Field(..., min_length=1, max_length=2000)
    spec: dict[str, Any] = Field(default_factory=dict)
    selected_node_ids: list[str] = Field(default_factory=list)
    selected_connection_id: Optional[str] = None
    measured_dims: dict[str, dict[str, float]] = Field(default_factory=dict)
    history: list[ChatHistoryTurn] = Field(default_factory=list)
    language: str = Field(default="zh", max_length=20)
    model: str = Field(default="qwen", max_length=64)
    diagram_id: Optional[str] = None


@router.post("/novak-concept-map/chat-edit")
async def novak_concept_map_chat_edit(
    req: NovakConceptMapChatEditRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_async_db, scope="function"),
) -> dict[str, Any]:
    """Plan and apply conversational incremental edits on a Novak concept map."""
    if not config.FEATURE_CONCEPT_MAP and not req.diagram_id:
        raise HTTPException(status_code=404, detail="Feature is disabled")
    if current_user is not None:
        await assert_student_ai_capability(db, current_user, request, "conversational_edit")

    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "novak_concept_map_chat_edit",
        identifier,
        max_requests=25,
        window_seconds=60,
    )
    await assert_collab_blocks_canvas_ai(req.diagram_id, current_user)

    raw_nodes_val = req.spec.get("nodes")
    raw_nodes: list[Any] = raw_nodes_val if isinstance(raw_nodes_val, list) else []
    if len(raw_nodes) > _MAX_NODES_FOR_CHAT_EDIT:
        raise HTTPException(status_code=400, detail="Concept map is too large for chat edit")

    user_id = current_user.id if current_user and hasattr(current_user, "id") else None
    organization_id = (
        getattr(current_user, "organization_id", None) if current_user and hasattr(current_user, "id") else None
    )

    dispatch_kwargs: dict[str, Any] = {
        "endpoint_path": "/api/novak-concept-map/chat-edit",
    }
    if user_id is not None:
        dispatch_kwargs["user_id"] = user_id
    if organization_id is not None:
        dispatch_kwargs["organization_id"] = organization_id

    history_rows = [{"role": turn.role, "content": turn.content} for turn in req.history[-6:]]

    try:
        result = await run_novak_chat_edit(
            instruction=req.instruction,
            spec=req.spec,
            selected_node_ids=req.selected_node_ids,
            selected_connection_id=req.selected_connection_id,
            measured_dims=req.measured_dims,
            history=history_rows,
            language=req.language,
            model=(req.model or "qwen").strip() or "qwen",
            dispatch_kwargs=dispatch_kwargs,
        )
    except LLMServiceError as exc:
        if is_passthrough_llm_error(exc):
            raise_http_for_llm_error(exc)
        logger.warning("novak_concept_map_chat_edit LLM error: %s", exc)
        raise_http_for_llm_error(exc)
    except LLM_CALL_FAILURES as exc:
        logger.warning("novak_concept_map_chat_edit call failure: %s", exc)
        raise HTTPException(status_code=502, detail="Concept map chat edit LLM request failed") from exc

    return {
        "success": result.success,
        "mutated": result.mutated,
        "reply": result.reply,
        "spec": result.spec,
        "summary": result.summary.to_dict(),
        "clarify_choices": result.clarify_choices,
    }
