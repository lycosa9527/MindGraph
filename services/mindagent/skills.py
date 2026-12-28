"""One bounded router, reusable teaching skills and a separate structured map contract."""

from typing import Literal, NamedTuple

from pydantic import BaseModel, ConfigDict

Focus = Literal[
    "general",
    "greeting",
    "lesson",
    "lesson_review",
    "misconception",
    "variation",
    "explanation",
    "comparison",
    "thinking_tools",
    "map_review",
]
Action = Literal["answer", "create_map", "edit_map"]


class Skill(NamedTuple):
    """An operator-facing name and the guidance used by the selected responder."""

    en: str
    zh: str
    guidance: str


TEACHING: dict[Focus, Skill] = {
    "general": Skill(
        "General Q&A",
        "通用问答",
        "Answer the question directly. Ground follow-ups in the supplied conversation, text or map. "
        "Do not assume an unrelated question requires a lesson plan.",
    ),
    "greeting": Skill(
        "Introduction",
        "介绍与功能",
        "Briefly introduce MindAgent and suggest a concrete teaching task. Do not claim access to "
        "uploaded files, external image generation or school records.",
    ),
    "lesson": Skill(
        "Lesson or activity",
        "教案与教学环节",
        "Distinguish a single activity from a full lesson. When the request refers to the current "
        "map, build the activity around its actual relationships, student actions and a learning check.",
    ),
    "lesson_review": Skill(
        "Lesson review",
        "教学设计评价",
        "Evaluate a supplied plan on thinking goals, problem context and cognitive conflict, thinking "
        "tools, and variation for transfer. Cite concrete evidence for each judgement and suggest a "
        "revision. If no plan is available, ask for its text instead of inventing one.",
    ),
    "misconception": Skill(
        "Cognitive conflict",
        "认知冲突与迷思诊断",
        "Identify the misconception, elicit a prediction, challenge it with an accessible counterexample, "
        "then ask students to reconcile the result and test the corrected idea in a new situation.",
    ),
    "variation": Skill(
        "Variation design",
        "变式设计",
        "State what stays invariant, vary one condition at a time and give worked answers. "
        "Explain the intended contrast and finish with a transfer task.",
    ),
    "explanation": Skill(
        "Student explanation",
        "学生讲解",
        "Teach in student-facing language. For a map, walk through named nodes in a sensible reading "
        "order. For a problem, state the givens and goal, solve and verify. Include a check for understanding.",
    ),
    "comparison": Skill(
        "Comparison",
        "对比分析",
        "Compare on shared dimensions, distinguishing similarities from differences. "
        "Give a concrete example that makes the most important distinction visible.",
    ),
    "thinking_tools": Skill(
        "Thinking tools",
        "思维工具指导",
        "Identify the thinking operation before recommending a visual tool. Explain why it fits, "
        "how to fill it and how to use it in class. Advice is not a request to create an editable map.",
    ),
    "map_review": Skill(
        "Map review",
        "图示评价",
        "Assess tool fit first, then conceptual accuracy, coverage and relationships rather than appearance. "
        "Anchor each judgement to supplied nodes or described links. If absent, request the map content.",
    ),
}

MAPS = {
    "create_map": Skill("Create map", "创建导图", "Propose a new root with a coherent hierarchy."),
    "edit_map": Skill("Edit map", "修改导图", "Propose only the requested edits against the existing revision."),
}

FOCUS_CHOICES = "; ".join(f"{key}: {skill.en}" for key, skill in TEACHING.items())


class Route(BaseModel):
    """Only fixed routing decisions may cross the content-free telemetry boundary."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    focus: Focus
    action: Action
    memory: bool
    retrieval: bool
    reason: Literal["planner", "explicit", "pending", "incompatible", "fallback"]

    @property
    def responder(self) -> Literal["teaching", "diagram"]:
        """Only the map specialist can propose a change."""
        return "teaching" if self.action == "answer" else "diagram"

    @property
    def skill(self) -> Skill:
        """Resolve the same skill used in the operator catalog."""
        if self.action == "answer":
            return TEACHING[self.focus]
        return MAPS[self.action]
