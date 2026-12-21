"""Map a teaching-design JSON object onto the Word template spec."""

from __future__ import annotations

import json
import re
from typing import Any

from services.mindmate.teaching_design_models import (
    ActivityStage,
    TeachingDesignSpec,
    ThinkingPointRow,
)

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def spec_from_mapping(payload: dict[str, Any]) -> TeachingDesignSpec:
    """Build a spec from an LLM JSON object."""
    thinking_rows: list[ThinkingPointRow] = []
    raw_points = payload.get("thinking_points")
    if isinstance(raw_points, list):
        for item in raw_points:
            if not isinstance(item, dict):
                continue
            category = str(item.get("category", "")).strip()
            point = str(item.get("point", "")).strip()
            if not category and not point:
                continue
            thinking_rows.append(
                ThinkingPointRow(
                    category=category,
                    point=point,
                    intent=str(item.get("intent", "")).strip(),
                )
            )
    activities: list[ActivityStage] = []
    raw_activities = payload.get("activities")
    if isinstance(raw_activities, list):
        for item in raw_activities:
            if not isinstance(item, dict):
                continue
            activities.append(
                ActivityStage(
                    title=str(item.get("title", "")).strip(),
                    teacher_actions=_string_list(item.get("teacher_actions")),
                    student_actions=_string_list(item.get("student_actions")),
                    intent=str(item.get("intent", "")).strip(),
                )
            )
    return TeachingDesignSpec(
        title=_plain_text(payload.get("title", "")),
        grade=_plain_text(payload.get("grade", "")),
        subject=_plain_text(payload.get("subject", "")),
        textbook=_plain_text(payload.get("textbook", "")),
        period=_plain_text(payload.get("period", "")),
        school=_plain_text(payload.get("school", "")),
        teacher=_plain_text(payload.get("teacher", "")),
        summary=_plain_text(payload.get("summary", "")),
        content_analysis=_plain_text(payload.get("content_analysis", "")),
        learner_analysis=_plain_text(payload.get("learner_analysis", "")),
        objectives=_plain_text(payload.get("objectives", "")),
        structure=_plain_text(payload.get("structure", "")),
        board_design=_plain_text(payload.get("board_design", "")),
        homework=_plain_text(payload.get("homework", "")),
        materials=_plain_text(payload.get("materials", "")),
        thinking_points=thinking_rows,
        activities=activities,
    )


def extract_json_object(raw: str) -> dict[str, Any]:
    """Parse a JSON object from an LLM reply that may wrap fences."""
    text = _JSON_FENCE_RE.sub("", (raw or "").strip()).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("LLM reply is not a JSON object")
    parsed = json.loads(text[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("LLM JSON is not an object")
    return parsed


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _plain_text(value: object) -> str:
    """Keep a string, and join a JSON list into separate lines."""
    if isinstance(value, list):
        return "\n".join(_string_list(value))
    if value is None:
        return ""
    return str(value).strip()
