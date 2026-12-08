"""Ask the classroom-page model for the lesson narration.

The open mind map and the canvas interactions stay in the existing page.
The model only writes the words that page reads.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional

from services.llm import llm_service

_REQUEST_TYPE = "classroom_interaction_page"
_ENDPOINT = "/api/classroom_interaction/lesson"
_MODEL = "classroom_page"
_OVERVIEW_LIMIT = 400
_LINE_LIMIT = 300
_HINT_LIMIT = 200
_NOTE_LIMIT = 500

_SYSTEM_ZH = (
    "你是课堂讲解撰写模型。不要输出 HTML 或代码，只输出一个 JSON 对象，不要用 markdown。"
    "字段：overview 是整张图的导语；branches 是数组，每项含 id 与 narration，"
    "id 只能使用给出的非中心节点；drawHint 是自主绘图的任务说明；"
    "note 把老师的补充需求改写成给学生看的一句话，没有补充需求时为空字符串。"
    "sparks 是最多 3 条发散提问，只在 activities 含 spark 时填写，不要复述节点原文；否则为空数组。"
    "图的位置、颜色、连线和交互由现成页面完成，不要描述坐标或操作步骤。"
    "讲解要符合学段、学科和课型。输出语言使用 language。"
)

_SYSTEM_EN = (
    "You write the narration for a classroom page. Do not output HTML or code. "
    "Return one JSON object and do not use markdown. "
    "Fields: overview introduces the whole map; branches is an array of id and narration, "
    "and id must be one of the given non-center nodes; drawHint is the free-draw task; "
    "note turns the teacher's extra request into one line for the student, or an empty string. "
    "sparks is up to 3 open questions, and only when activities includes spark; "
    "do not quote node text. Otherwise sparks is an empty array. "
    "The existing page draws the map and runs the interactions. Do not describe coordinates or controls. "
    "Match the stage, subject, and lesson type. Write in the language field."
)


@dataclass(frozen=True)
class LessonNodeOutline:
    """One node the narration may name."""

    node_id: str
    text: str
    topic: bool


@dataclass(frozen=True)
class LessonEdgeOutline:
    """One connector the narration may name."""

    source: str
    target: str


@dataclass(frozen=True)
class LessonPageInput:
    """Form fields and the map outline for one page."""

    language: str
    stage: str
    subject: str
    lesson_kind: str
    notes: str
    title: str
    activities: tuple[str, ...]
    nodes: tuple[LessonNodeOutline, ...]
    edges: tuple[LessonEdgeOutline, ...]


@dataclass(frozen=True)
class LessonBranchLine:
    """Narration for one branch."""

    node_id: str
    narration: str


@dataclass(frozen=True)
class LessonScript:
    """Words the existing classroom page displays."""

    overview: str
    branches: tuple[LessonBranchLine, ...]
    sparks: tuple[str, ...]
    draw_hint: str
    note: str


def lesson_script_messages(spec: LessonPageInput) -> tuple[str, str]:
    """System and user messages for one narration."""
    system = _SYSTEM_ZH if spec.language.startswith("zh") else _SYSTEM_EN
    payload = {
        "language": spec.language,
        "stage": spec.stage,
        "subject": spec.subject,
        "lessonKind": spec.lesson_kind,
        "notes": spec.notes,
        "title": spec.title,
        "activities": list(spec.activities),
        "nodes": [{"id": node.node_id, "text": node.text, "topic": node.topic} for node in spec.nodes],
        "edges": [{"source": edge.source, "target": edge.target} for edge in spec.edges],
    }
    return system, json.dumps(payload, ensure_ascii=False)


def _clip_text(value: object, limit: int) -> str:
    """Keep one model string on a single clipped line."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def _branch_lines(value: object, allowed: set[str]) -> tuple[LessonBranchLine, ...]:
    """Keep narrations whose ids belong to the open map."""
    if not isinstance(value, list):
        return ()
    seen: set[str] = set()
    lines: list[LessonBranchLine] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        node_id = item.get("id")
        if not isinstance(node_id, str) or node_id not in allowed or node_id in seen:
            continue
        narration = _clip_text(item.get("narration"), _LINE_LIMIT)
        if not narration:
            continue
        seen.add(node_id)
        lines.append(LessonBranchLine(node_id, narration))
        if len(lines) >= 80:
            break
    return tuple(lines)


def _sparks(value: object) -> tuple[str, ...]:
    """Keep up to three spark prompts."""
    if not isinstance(value, list):
        return ()
    lines: list[str] = []
    for item in value:
        text = _clip_text(item, _LINE_LIMIT)
        if not text:
            continue
        lines.append(text)
        if len(lines) >= 3:
            break
    return tuple(lines)


def extract_lesson_script(raw: str, spec: LessonPageInput) -> LessonScript:
    """Read the narration object and drop anything that is not on this map."""
    text = raw.strip()
    if text.startswith("```"):
        lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no_script")
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError("no_script") from exc
    if not isinstance(parsed, dict):
        raise ValueError("no_script")
    allowed = {node.node_id for node in spec.nodes if not node.topic}
    return LessonScript(
        overview=_clip_text(parsed.get("overview"), _OVERVIEW_LIMIT),
        branches=_branch_lines(parsed.get("branches"), allowed),
        sparks=_sparks(parsed.get("sparks")),
        draw_hint=_clip_text(parsed.get("drawHint"), _HINT_LIMIT),
        note=_clip_text(parsed.get("note"), _NOTE_LIMIT),
    )


async def write_lesson_script(
    spec: LessonPageInput,
    *,
    user_id: Optional[int],
    organization_id: Optional[int],
) -> LessonScript:
    """Ask the classroom-page model for narration. The page itself is not generated here."""
    system, prompt = lesson_script_messages(spec)
    raw = await llm_service.chat(
        prompt=prompt,
        system_message=system,
        model=_MODEL,
        temperature=0.4,
        max_tokens=8000,
        timeout=180,
        user_id=user_id,
        organization_id=organization_id,
        request_type=_REQUEST_TYPE,
        diagram_type="mind_map",
        endpoint_path=_ENDPOINT,
        use_knowledge_base=False,
    )
    if isinstance(raw, list):
        raw = raw[0] if raw else ""
    return extract_lesson_script(str(raw), spec)
