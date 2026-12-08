"""Classroom interaction narration.

The button sends the confirmation form and the open map's labels.
A dedicated model writes the narration. The page itself is the existing
canvas interaction page, built from the open diagram.
"""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from models.domain.auth import User
from services.classroom_interaction_lesson import (
    LessonEdgeOutline,
    LessonNodeOutline,
    LessonPageInput,
    write_lesson_script,
)
from services.infrastructure.http.error_handler import LLMServiceError
from services.infrastructure.http.llm_http_errors import raise_http_for_llm_error
from services.utils.error_types import JSON_PARSE_ERRORS
from utils.auth import get_current_user
from utils.chinese_language_policy import coerce_generation_language, guard_user_visible

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/classroom_interaction", tags=["classroom_interaction"])

_ACTIVITIES = ("guide", "sheet", "quiz", "draw", "spark", "compare", "refine")


def _clip(value: str, limit: int) -> str:
    """Keep form text inside the prompt budget."""
    return value.strip()[:limit]


class LessonNodeIn(BaseModel):
    """One node label from the open mind map."""

    id: str = Field(min_length=1, max_length=80)
    text: str = ""
    topic: bool = False

    @field_validator("text")
    @classmethod
    def clip_text(cls, value: str) -> str:
        """Clip a node label."""
        return _clip(value, 200)


class LessonEdgeIn(BaseModel):
    """One connector from the open mind map."""

    source: str = ""
    target: str = ""

    @field_validator("source", "target")
    @classmethod
    def clip_endpoint(cls, value: str) -> str:
        """Clip a node id."""
        return _clip(value, 80)


class LessonPageBody(BaseModel):
    """Confirmation card plus the open map's labels."""

    model_config = ConfigDict(populate_by_name=True)

    language: str = "zh"
    stage: str = ""
    subject: str = ""
    lesson_kind: str = Field(default="", alias="lessonKind")
    notes: str = ""
    title: str = ""
    activities: list[Literal["guide", "sheet", "quiz", "draw", "spark", "compare", "refine"]] = Field(
        default_factory=list
    )
    nodes: list[LessonNodeIn] = Field(default_factory=list, max_length=80)
    edges: list[LessonEdgeIn] = Field(default_factory=list, max_length=160)

    @field_validator("stage", "subject", "lesson_kind", "title")
    @classmethod
    def clip_label(cls, value: str) -> str:
        """Clip a short form label."""
        return _clip(value, 120)

    @field_validator("notes")
    @classmethod
    def clip_notes(cls, value: str) -> str:
        """Clip the teacher's extra request."""
        return _clip(value, 500)


def _failure_message(language: str) -> str:
    """Message when the model reply cannot be used."""
    if language.startswith("zh"):
        return "模型没有写出可用的讲解，请再试一次。"
    return "The model did not return usable narration. Try again."


@router.post("/lesson")
async def generate_lesson_page(
    body: LessonPageBody,
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Write narration for the existing classroom page."""
    if not body.nodes:
        raise HTTPException(status_code=400, detail="nodes required")
    language = coerce_generation_language(
        body.language,
        body.title,
        body.notes,
        body.subject,
        body.stage,
    )
    activities = tuple(activity for activity in body.activities if activity in _ACTIVITIES)
    spec = LessonPageInput(
        language=language,
        stage=body.stage,
        subject=body.subject,
        lesson_kind=body.lesson_kind,
        notes=body.notes,
        title=body.title,
        activities=activities,
        nodes=tuple(LessonNodeOutline(node.id, node.text, node.topic) for node in body.nodes),
        edges=tuple(LessonEdgeOutline(edge.source, edge.target) for edge in body.edges),
    )
    try:
        script = await write_lesson_script(
            spec,
            user_id=current_user.id,
            organization_id=current_user.organization_id,
        )
    except LLMServiceError as exc:
        raise_http_for_llm_error(exc)
    except JSON_PARSE_ERRORS as exc:
        logger.warning("[ClassroomInteraction] unusable lesson script: %s", exc)
        raise HTTPException(status_code=502, detail=_failure_message(language)) from exc
    payload = {
        "overview": script.overview,
        "branches": [{"id": item.node_id, "narration": item.narration} for item in script.branches],
        "sparks": list(script.sparks),
        "drawHint": script.draw_hint,
        "note": script.note,
    }
    visible = guard_user_visible(payload)
    if not isinstance(visible, dict):
        raise HTTPException(status_code=502, detail=_failure_message(language))
    return visible
