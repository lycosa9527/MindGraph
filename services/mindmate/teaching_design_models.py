"""Typed spec for filling the BNU thinking-classroom teaching-design DOCX."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ThinkingPointRow:
    """One 思维训练点 table row."""

    category: str
    point: str = ""
    intent: str = ""


@dataclass
class ActivityStage:
    """One 学习活动设计 stage (环节)."""

    title: str
    teacher_actions: list[str] = field(default_factory=list)
    student_actions: list[str] = field(default_factory=list)
    intent: str = ""


@dataclass
class TeachingDesignSpec:
    """Mapped teaching-design fields for the official Word template."""

    title: str = ""
    grade: str = ""
    subject: str = ""
    textbook: str = ""
    period: str = ""
    school: str = ""
    teacher: str = ""
    summary: str = ""
    content_analysis: str = ""
    learner_analysis: str = ""
    objectives: str = ""
    structure: str = ""
    board_design: str = ""
    homework: str = ""
    materials: str = ""
    thinking_points: list[ThinkingPointRow] = field(default_factory=list)
    activities: list[ActivityStage] = field(default_factory=list)
