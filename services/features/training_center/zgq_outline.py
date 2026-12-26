"""Shared ZGQ syllabus and bootstrap defaults for unpublished sections."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import Any

from pydantic import BaseModel, ConfigDict, StrictInt

from models.domain.training_center import TrainingCenterCourse, TrainingCenterLesson
from services.features.training_center.course_storage import lesson_key
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.validate import clean_duration_ms, clean_title

COURSE_ID = "7f3a1c2e-4b58-4d1a-9e60-a1c0de000001"


@dataclass(frozen=True)
class Section:
    """The section number, not the filename revision, determines the published identity."""

    lecture: int
    number: int
    title: str
    duration_ms: int
    source: str

    @property
    def lesson_id(self) -> str:
        """Keep the existing publisher's first lesson ID and reserve a slot for each part."""
        return f"7f3a1c2e-4b58-4d1a-9e60-a1c0de{self.lecture:04d}{self.number:02d}"

    @property
    def object_key(self) -> str:
        """Keep stable basenames inside the course's own directory."""
        if (self.lecture, self.number) == (1, 1):
            return lesson_key(COURSE_ID, "chapter-01.mp4")
        return lesson_key(COURSE_ID, f"zgq-{self.lecture:02d}-{self.number:02d}.mp4")

    @property
    def heading(self) -> str:
        """Lecture headings and section titles are course content from the title cards."""
        return f"第{self.lecture}讲 · {_LECTURES[self.lecture - 1]}"


_LECTURES = (
    "从思维训练到思维教学",
    "促进深度学习的思维发展型课堂",
    "教学目标设定：思维目标要记牢",
    "问题情境创设：认知冲突不可少",
    "隐性思维显性化：思维图示理思考（上）",
    "隐性思维显性化：思维图示理思考（下）",
    "显性思维策略化：适时工具来引导",
    "高效思维自动化：变式运用火候到",
    "从 POE 教学法到知识整合教学理论",
    "智能体赋能思维发展型课堂教学设计",
)

SECTIONS = (
    Section(1, 1, "为什么需要思维训练？", 794_240, "第1讲01.mp4"),
    Section(1, 2, "什么是思维训练？", 918_304, "第1讲02.mp4"),
    Section(1, 3, "思维训练训练什么？", 1_407_271, "第1讲03.mp4"),
    Section(1, 4, "如何进行思维训练？", 679_324, "第1讲04.mp4"),
    Section(1, 5, "从思维训练到思维教学", 810_122, "第1讲05.mp4"),
    Section(2, 1, "什么是浅表学习？", 1_630_183, "2讲1节修订版.mp4"),
    Section(2, 2, "什么是深度学习？", 1_871_276, "第2讲02.mp4"),
    Section(2, 3, "什么是思维发展型课堂？", 1_135_620, "第2讲03.mp4"),
    Section(3, 1, "什么是思维目标？", 1_819_426, "第3讲01.mp4"),
    Section(3, 2, "如何设定思维目标？", 528_115, "第3讲02.mp4"),
    Section(4, 1, "从前概念到科学概念", 976_633, "第4讲01修订版.mp4"),
    Section(4, 2, "认知冲突促进概念转变", 906_509, "第4讲02.mp4"),
    Section(5, 1, "八大思维图示概览", 860_579, "第5讲01.mp4"),
    Section(5, 2, "圆圈图、气泡图与双气泡图", 980_325, "第5讲02修订版.mp4"),
    Section(5, 3, "树形图和括号图", 665_647, "第5讲03.mp4"),
    Section(5, 4, "流程图和复流程图", 459_361, "第5讲04.mp4"),
    Section(5, 5, "桥形图", 397_131, "第5讲05.mp4"),
    Section(6, 1, "思维导图", 749_797, "第6讲01.mp4"),
    Section(6, 2, "概念图", 1_240_041, "第6讲02.mp4"),
    Section(6, 3, "思维可视化作品的鉴赏", 951_602, "第6讲03.mp4"),
    Section(7, 1, "认识思维策略工具", 2_417_852, "第7讲01.mp4"),
    Section(7, 2, "应用思维策略工具", 1_335_893, "第7讲02.mp4"),
    Section(8, 1, "为什么需要变式教学？", 623_805, "第8讲01.mp4"),
    Section(8, 2, "什么是变式教学？", 1_309_654, "第8讲02.mp4"),
    Section(9, 1, "学习实质发生了吗？", 811_887, "第9讲01.mp4"),
    Section(9, 2, "POE 教学法：认知冲突的必要性", 497_140, "第9讲02.mp4"),
    Section(9, 3, "知识整合教学理论：辨分的核心地位", 662_559, "第9讲03.mp4"),
    Section(10, 1, "数智化时代更需要思维教学", 1_259_011, "第10讲01.mp4"),
    Section(10, 2, "经典思维教学理论回顾", 312_100, "第10讲02.mp4"),
    Section(10, 3, "MindMate 智能体赋能思维教学", 539_841, "10讲03修订版.mp4"),
)
_BY_ID = {section.lesson_id: section for section in SECTIONS}


class OutlineLesson(BaseModel):
    """Editable metadata only; media, identity and publishing state are not writable."""

    model_config = ConfigDict(extra="forbid")
    id: str
    title: str
    duration_ms: StrictInt
    lecture_title: str


def _catalog_title(section: Section, original: str) -> str:
    """Replace filename labels, but respect titles already edited in the catalog."""
    if original.removesuffix(".mp4") in {
        section.source.removesuffix(".mp4"),
        f"第{section.lecture}讲{section.number:02d}",
    }:
        return section.title
    return original


def _base_fields(section: Section, lesson: TrainingCenterLesson | None) -> dict[str, Any]:
    return {
        "id": section.lesson_id,
        "title": section.title if lesson is None else _catalog_title(section, lesson.title),
        "duration_ms": section.duration_ms if lesson is None else lesson.duration_ms,
        "lecture_title": section.heading,
    }


_DEFAULT_ORDER = [{"id": key} for key in _BY_ID]


def lesson_fields(course: TrainingCenterCourse, lesson: TrainingCenterLesson) -> dict[str, Any]:
    """Resolve a real lesson without modifying the catalog-backed ORM row."""
    if course.id == COURSE_ID and lesson.id in _BY_ID:
        for index, patch in enumerate(course.outline_overrides or _DEFAULT_ORDER):
            if patch["id"] == lesson.id:
                # A planned duration or old override must never mask the published cut.
                return {
                    **_base_fields(_BY_ID[lesson.id], lesson),
                    **patch,
                    "duration_ms": lesson.duration_ms,
                    "sort_order": index,
                    "quiz_required": bool(lesson.object_key),
                }
    fields: dict[str, Any] = {
        "id": lesson.id,
        "title": lesson.title,
        "duration_ms": lesson.duration_ms,
        "sort_order": lesson.sort_order,
        "quiz_required": bool(lesson.object_key),
    }
    if course.id != COURSE_ID and lesson.object_key:
        for patch in course.outline_overrides or []:
            if patch["id"] == lesson.id and "lecture_title" in patch:
                fields["lecture_title"] = patch["lecture_title"]
                break
    return fields


def with_planned_sections(course: TrainingCenterCourse, lessons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge real rows by ID; planned rows never enter the database or certificate gate."""
    if course.id != COURSE_ID:
        return lessons
    existing = {item["id"]: item for item in lessons}
    result = []
    for index, patch in enumerate(course.outline_overrides or _DEFAULT_ORDER):
        key = str(patch["id"])
        row = existing.pop(key, None)
        if row is None:
            row = {
                **_base_fields(_BY_ID[key], None),
                **patch,
                "sort_order": index,
                "status": "planned",
                "has_video": False,
                "playback": "",
                "chapters": [],
                "credited_ms": 0,
                "max_position_ms": 0,
                "resume_ms": 0,
                "last_activity_at": None,
                "required_ms": 0,
                "complete": False,
            }
        result.append(row)
    result.extend(existing.values())
    return result


def outline_revision(rows: Sequence[dict[str, Any]]) -> str:
    """Hash only the ordered editable fields, not learner progress or unrelated rows."""
    values = [
        (row["id"], row["title"], row["duration_ms"], row["lecture_title"]) for row in rows if row["id"] in _BY_ID
    ]
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def clean_outline(lessons: list[OutlineLesson]) -> list[dict[str, Any]]:
    """Validate the same complete, ordered set for author edits and COS imports."""
    if len(lessons) != len(SECTIONS) or {row.id for row in lessons} != _BY_ID.keys():
        raise TrainingCenterError("bad_outline")
    return clean_outline_rows(lessons)


def clean_outline_rows(lessons: list[OutlineLesson]) -> list[dict[str, Any]]:
    """Both outline editors require nonempty labels and contiguous lecture blocks."""
    rows = []
    try:
        for row in lessons:
            rows.append(
                {
                    "id": row.id,
                    "title": clean_title(row.title),
                    "lecture_title": clean_title(row.lecture_title),
                    "duration_ms": clean_duration_ms(row.duration_ms),
                }
            )
    except TrainingCenterError as exc:
        raise TrainingCenterError("bad_outline") from exc
    groups = [name for name, _ in groupby(rows, key=lambda item: item["lecture_title"])]
    if len(groups) != len(set(groups)) or any(not item["duration_ms"] for item in rows):
        raise TrainingCenterError("bad_outline")
    return rows


def apply_outline(
    course: TrainingCenterCourse, lessons: Sequence[TrainingCenterLesson], revision: str, edits: list[OutlineLesson]
) -> str:
    """Save order and field-level differences so later publication can supply untouched fields."""
    rows = clean_outline(edits)
    current = with_planned_sections(course, [lesson_fields(course, lesson) for lesson in lessons])
    if revision != outline_revision(current):
        raise TrainingCenterError("outline_conflict")
    catalog = {lesson.id: lesson for lesson in lessons}
    previous = {row["id"]: row for row in course.outline_overrides or []}
    overrides = []
    for row in rows:
        key = row["id"]
        base = _base_fields(_BY_ID[key], catalog.get(key))
        if key in catalog and row["duration_ms"] != base["duration_ms"]:
            raise TrainingCenterError("bad_outline")
        patch = {"id": key}
        for field, value in row.items():
            if key in catalog and field == "duration_ms":
                continue
            if value != base[field] or previous.get(key, {}).get(field) == value:
                patch[field] = value
        overrides.append(patch)
    course.outline_overrides = overrides
    return outline_revision(rows)
