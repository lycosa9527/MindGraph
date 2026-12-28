"""
Pydantic intermediate representation (IR) schemas for Novak hierarchical concept maps.

Defines strongly typed models for focus analysis, concept pools, propositions,
bipartite folded graphs, layout coordinates, validation diagnostics, and scoring.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ConceptNodeKind = Literal["concept", "example"]
PropositionKind = Literal["static", "dynamic"]
LayoutHintKind = Literal["vertical", "horizontal_chain"]
TopologyClass = Literal["Net", "Spoke", "Chain", "Fragmented"]
IssueSeverity = Literal["error", "warning"]
HandleSide = Literal["top", "bottom", "left", "right"]
TargetGradeKind = Literal["primary", "middle", "high", "university", "general"]
SemanticPatchOp = Literal["rephrase_edge", "flip_edge", "delete_edge", "rename_concept"]


def _strip_text(value: str) -> str:
    """Normalize leading/trailing whitespace on string fields."""
    return " ".join(value.strip().split())


class FocusBrief(BaseModel):
    """Structured blueprint extracted from the user's focus question."""

    model_config = ConfigDict(extra="ignore")

    original_query: str = Field(..., min_length=1)
    focus_question: str = Field(..., min_length=1)
    root_concept: str = Field(..., min_length=1)
    branch_groups: list[str] = Field(default_factory=list)
    language: str = Field(default="zh")
    domain: str = Field(default="")
    target_grade: TargetGradeKind = Field(default="general")
    must_include_concepts: list[str] = Field(default_factory=list)
    subject_artifacts_hint: str = Field(default="")

    @field_validator("original_query", "focus_question", "root_concept")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        """Trim and collapse whitespace on required strings."""
        cleaned = _strip_text(value)
        if not cleaned:
            raise ValueError("Field must not be empty")
        return cleaned


class NovakConcept(BaseModel):
    """Single concept or concrete example node in a Novak concept map."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    level: int = Field(default=0, ge=0, le=8)
    branch_group: str = Field(default="root")
    node_type: ConceptNodeKind = Field(default="concept")
    variants: list[str] = Field(default_factory=list)
    source_evidence: str | None = Field(default=None)

    @field_validator("id", "label", "branch_group")
    @classmethod
    def normalize_fields(cls, value: str) -> str:
        """Trim identifier and label strings."""
        return _strip_text(value)


class NovakProposition(BaseModel):
    """Directed semantic proposition: from_concept --(linking_phrase)--> to_concept."""

    model_config = ConfigDict(extra="ignore")

    id: str | None = Field(default=None)
    from_concept: str = Field(..., min_length=1)
    linking_phrase: str = Field(...)
    to_concept: str = Field(..., min_length=1)
    proposition_type: PropositionKind = Field(default="dynamic")
    is_cross_link: bool = Field(default=False)
    layout_hint: LayoutHintKind = Field(default="vertical")
    rationale: str | None = Field(default=None)

    @field_validator("from_concept", "linking_phrase", "to_concept")
    @classmethod
    def normalize_proposition_fields(cls, value: str) -> str:
        """Trim proposition endpoints and linking phrase text."""
        return _strip_text(value)


class NovakGraphIR(BaseModel):
    """Complete pre-layout intermediate representation of a Novak concept map."""

    model_config = ConfigDict(extra="ignore")

    schema_version: str = Field(default="1.0")
    focus_question: str = Field(..., min_length=1)
    language: str = Field(default="zh")
    domain: str = Field(default="")
    target_grade: TargetGradeKind = Field(default="general")
    must_include_concepts: list[str] = Field(default_factory=list)
    subject_artifacts_hint: str = Field(default="")
    root_concept_id: str | None = Field(default=None)
    branch_order: list[str] = Field(default_factory=list)
    concepts: list[NovakConcept] = Field(default_factory=list)
    propositions: list[NovakProposition] = Field(default_factory=list)
    parking_lot: list[str] = Field(default_factory=list)

    @field_validator("focus_question")
    @classmethod
    def normalize_focus_question(cls, value: str) -> str:
        """Trim whitespace around the focus question."""
        cleaned = _strip_text(value)
        if not cleaned:
            raise ValueError("focus_question must not be empty")
        return cleaned

    def resolved_root_id(self) -> str | None:
        """Resolve the Level-0 root concept identifier if concepts exist."""
        if not self.concepts:
            return None
        concept_ids = {concept.id for concept in self.concepts}
        if self.root_concept_id and self.root_concept_id in concept_ids:
            return self.root_concept_id
        level_zero = [concept.id for concept in self.concepts if concept.level == 0]
        if level_zero:
            return level_zero[0]
        min_level_concept = min(self.concepts, key=lambda item: item.level)
        return min_level_concept.id


class BipartiteLinkingPhrase(BaseModel):
    """Folded linking phrase node supporting 1:N, N:1, and M:N propositions."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    proposition_type: PropositionKind = Field(default="dynamic")
    is_cross_link: bool = Field(default=False)
    layout_hint: LayoutHintKind = Field(default="vertical")
    source_ids: list[str] = Field(default_factory=list)
    target_ids: list[str] = Field(default_factory=list)


class BipartiteEdge(BaseModel):
    """Alternating edge in a CXL-isomorphic bipartite concept map."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1)
    source: str = Field(..., min_length=1)
    target: str = Field(..., min_length=1)
    has_arrow: bool = Field(default=False)
    is_cross_link: bool = Field(default=False)
    layout_hint: LayoutHintKind = Field(default="vertical")


class BipartiteConceptMap(BaseModel):
    """IHMC CXL-isomorphic bipartite concept map (concepts <-> linking phrases)."""

    model_config = ConfigDict(extra="ignore")

    focus_question: str
    language: str = Field(default="zh")
    domain: str = Field(default="")
    root_concept_id: str | None = Field(default=None)
    branch_order: list[str] = Field(default_factory=list)
    concepts: list[NovakConcept] = Field(default_factory=list)
    linking_phrases: list[BipartiteLinkingPhrase] = Field(default_factory=list)
    edges: list[BipartiteEdge] = Field(default_factory=list)
    propositions: list[NovakProposition] = Field(default_factory=list)
    parking_lot: list[str] = Field(default_factory=list)


class NodeBoxLayout(BaseModel):
    """Computed 2D top-left position and estimated box dimensions for a node."""

    model_config = ConfigDict(extra="ignore")

    node_id: str
    kind: Literal["focus_question", "concept", "linking_phrase"]
    x: float
    y: float
    width: float
    height: float
    corridor: Literal["main", "left", "right"] = Field(default="main")


class EdgeRouteLayout(BaseModel):
    """Resolved anchor sides and handle ids for a bipartite edge."""

    model_config = ConfigDict(extra="ignore")

    edge_id: str
    source_side: HandleSide
    target_side: HandleSide
    source_handle: str
    target_handle: str


class NovakLayoutResult(BaseModel):
    """Complete deterministic 2D Sugiyama layout for a bipartite concept map."""

    model_config = ConfigDict(extra="ignore")

    nodes: dict[str, NodeBoxLayout] = Field(default_factory=dict)
    edges: dict[str, EdgeRouteLayout] = Field(default_factory=dict)
    branch_order: list[str] = Field(default_factory=list)
    crossing_count: int = Field(default=0, ge=0)
    canvas_width: float = Field(default=0.0, ge=0.0)
    canvas_height: float = Field(default=0.0, ge=0.0)


class ValidationIssue(BaseModel):
    """Single structural or pedagogical diagnostic produced by the validator."""

    model_config = ConfigDict(extra="ignore")

    code: str
    severity: IssueSeverity
    message: str
    target_ids: list[str] = Field(default_factory=list)


class VossenTopologyMetrics(BaseModel):
    """Degree and topology metrics inspired by Vossen et al. (2025) and Kinchin."""

    model_config = ConfigDict(extra="ignore")

    concept_count: int = 0
    proposition_count: int = 0
    hierarchy_depth: int = 0
    mean_degree: float = 0.0
    std_degree: float = 0.0
    q3_degree: float = 0.0
    max_degree: int = 0
    cross_link_count: int = 0
    dynamic_proposition_ratio: float = 0.0
    topology_class: TopologyClass = "Fragmented"


class NovakScoreSummary(BaseModel):
    """Novak-Gowin (1984) quantitative structural score breakdown."""

    model_config = ConfigDict(extra="ignore")

    proposition_score: int = 0
    hierarchy_score: int = 0
    cross_link_score: int = 0
    example_score: int = 0
    total_score: int = 0


class NovakValidationReport(BaseModel):
    """Full deterministic validation and scoring output for a NovakGraphIR."""

    model_config = ConfigDict(extra="ignore")

    is_valid: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    metrics: VossenTopologyMetrics = Field(default_factory=VossenTopologyMetrics)
    score: NovakScoreSummary = Field(default_factory=NovakScoreSummary)

    def format_feedback_for_llm(self) -> str:
        """Render actionable defect bullets for an LLM refinement pass."""
        if not self.issues:
            return "No structural issues detected."
        lines: list[str] = []
        for idx, issue in enumerate(self.issues, start=1):
            targets = f" [{', '.join(issue.target_ids)}]" if issue.target_ids else ""
            lines.append(f"{idx}. ({issue.severity.upper()} / {issue.code}){targets}: {issue.message}")
        return "\n".join(lines)


class SemanticAuditPatch(BaseModel):
    """Single atomic factual, causal, example, or grade-level patch from Stage 5a."""

    model_config = ConfigDict(extra="ignore")

    op: SemanticPatchOp
    edge_index: int | None = Field(default=None, ge=1)
    from_concept: str | None = Field(default=None)
    to_concept: str | None = Field(default=None)
    new_from_concept: str | None = Field(default=None)
    new_linking_phrase: str | None = Field(default=None)
    proposition_type: PropositionKind | None = Field(default=None)
    concept_id: str | None = Field(default=None)
    new_label: str | None = Field(default=None)
    new_node_type: ConceptNodeKind | None = Field(default=None)
    reason: str = Field(default="")
