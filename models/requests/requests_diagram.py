"""Diagram Generation and Storage Request Models.

Pydantic models for validating diagram generation, export, and storage API requests.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from services.knowledge.doc_summary_limits import DOC_SUMMARY_MAX_INPUT_CHARS
from utils.prompt_output_languages import is_prompt_output_language, prompt_output_language_code

from ..common import DiagramType, LLMModel


def _validate_prompt_output_language(value: str) -> str:
    """Ensure API language is in the prompt-output registry."""
    if not is_prompt_output_language(value):
        raise ValueError("Language must be a supported generation language code")
    return value


def _validate_dify_output_language(value: str) -> str:
    """Accept a registry code or the English name Dify sends; blank means the zh default."""
    if not (value or "").strip():
        return "zh"
    code = prompt_output_language_code(value)
    if code is None:
        raise ValueError("Language must be a supported generation language code or English name")
    return code


def _coerce_prompt_output_language(value: str) -> str:
    """Default invalid codes to zh (lenient validators for optional fields)."""
    lowered = (value or "zh").lower().strip()
    if is_prompt_output_language(lowered):
        return lowered
    return "zh"


class GenerateRequest(BaseModel):
    """Request model for /api/generate endpoint"""

    prompt: str = Field(
        default="",
        max_length=10000,
        description="User prompt for diagram generation (may be empty for dimension-only mode)",
    )
    diagram_type: Optional[DiagramType] = Field(None, description="Diagram type (auto-detected if not provided)")
    language: str = Field(
        "zh",
        description="Language code for diagram generation (see prompt output registry)",
    )
    secondary_language: Optional[str] = Field(
        None,
        description="Second diagram language. Omitted keeps the single-language path.",
    )
    llm: LLMModel = Field(LLMModel.EXPRESS, description="LLM model to use")
    models: Optional[List[str]] = Field(
        None,
        description=("List of models for parallel generation (e.g., ['qwen', 'deepseek', 'kimi', 'doubao'])"),
    )
    dimension_preference: Optional[str] = Field(None, description="Optional dimension preference for certain diagrams")
    request_type: Optional[str] = Field(
        "diagram_generation",
        description=("Request type for token tracking: 'diagram_generation' or 'autocomplete'"),
    )
    diagram_id: Optional[str] = Field(
        None,
        description="Current saved diagram id (for collaboration / owner checks on autocomplete)",
    )
    knowledge_package_id: Optional[int] = Field(
        None,
        description="Personal knowledge folder for this generation when the diagram is not saved yet.",
    )
    use_rag: Optional[bool] = Field(
        False,
        description=("Whether to use RAG (Knowledge Space) context for enhanced diagram generation"),
    )
    rag_top_k: Optional[int] = Field(5, ge=1, le=10, description="Number of RAG context chunks to retrieve (1-10)")
    rag_document_ids: Optional[List[int]] = Field(
        None,
        description="Explicit document ids to scope RAG retrieval (overrides package resolution)",
    )
    # Bridge map specific: existing analogy pairs for auto-complete
    # (preserve user's pairs, only identify relationship)
    existing_analogies: Optional[List[Dict[str, str]]] = Field(
        None,
        description=("Existing bridge map analogy pairs [{left, right}, ...] for auto-complete mode"),
    )
    # Fixed dimension: user-specified dimension that should be preserved
    # (used for tree_map, brace_map, and bridge_map)
    fixed_dimension: Optional[str] = Field(
        None,
        description=(
            "User-specified dimension/relationship pattern that should be "
            "preserved (classification dimension for tree_map, "
            "decomposition dimension for brace_map, "
            "relationship pattern for bridge_map)"
        ),
    )
    # Dimension-only mode: user has specified dimension but no topic
    # (used for tree_map and brace_map)
    dimension_only_mode: Optional[bool] = Field(
        None,
        description=(
            "Flag indicating dimension-only mode where user has specified "
            "dimension but no topic (generate topic and children based on "
            "dimension)"
        ),
    )
    # Concept map: relationship-only mode (generate label for link between two concepts)
    concept_map_relationship_only: Optional[bool] = Field(
        None, description="Generate only the relationship label between two concepts"
    )
    concept_a: Optional[str] = Field(None, description="First concept text for relationship-only mode")
    concept_b: Optional[str] = Field(None, description="Second concept text for relationship-only mode")
    concept_map_topic: Optional[str] = Field(
        None,
        description="Topic of the concept map (main concept) for focused relationship generation",
    )
    link_direction: Optional[str] = Field(
        None,
        description=(
            "Concept map link arrow direction: 'source_to_target' (A→B), "
            "'target_to_source' (B→A), 'both' (bidirectional), 'none' (parallel/no arrow)"
        ),
    )
    generation_instructions: Optional[str] = Field(
        None,
        max_length=5000,
        description="Optional generation requirements separate from the main prompt (canvas one-sentence)",
    )
    locked_topic: Optional[str] = Field(
        None,
        max_length=500,
        description=(
            "Canvas central topic that must not change on autocomplete "
            "(server overwrites returned topic/title/whole/event)"
        ),
    )
    # Mind map branch sub-graph expansion (canvas floating toolbar)
    mind_map_topic: Optional[str] = Field(
        None,
        max_length=500,
        description="Central mind map topic when expanding a branch with AI",
    )
    expand_branch: Optional[str] = Field(
        None,
        max_length=500,
        description="Branch label to expand with AI-generated sub-branches",
    )
    reference_branches: Optional[List[str]] = Field(
        None,
        description="Sibling or top-level branch labels for LLM context during branch expand",
    )
    existing_branch_children: Optional[List[str]] = Field(
        None,
        description="Existing child labels under expand_branch to avoid duplicating",
    )
    parent_branch: Optional[str] = Field(
        None,
        max_length=500,
        description="Parent branch label when expand_branch is not a top-level branch",
    )
    skip_cache: Optional[bool] = Field(
        False,
        description="Bypass the org result cache and generate a fresh spec without storing it",
    )

    @field_validator("language")
    @classmethod
    def validate_generate_language(cls, value: str) -> str:
        """Reject unknown generation language codes."""
        return _validate_prompt_output_language(value)

    @field_validator("secondary_language")
    @classmethod
    def validate_secondary_language(cls, value: Optional[str]) -> Optional[str]:
        """Empty means single-language generation. A code must be in the registry."""
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        return _validate_prompt_output_language(cleaned)

    @field_validator("reference_branches", "existing_branch_children")
    @classmethod
    def cap_branch_context_lists(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        """Bound branch-context list size and label length for LLM prompts."""
        if not value:
            return value
        capped: List[str] = []
        for item in value[:24]:
            label = str(item).strip()[:200]
            if label and label not in capped:
                capped.append(label)
        return capped or None

    @field_validator("diagram_type", mode="before")
    @classmethod
    def normalize_diagram_type(cls, v):
        """Normalize diagram type aliases (e.g., 'mindmap' -> 'mind_map')"""
        if v is None:
            return v

        # Convert to string if it's already an enum
        v_str = v.value if hasattr(v, "value") else str(v)

        # Normalize known aliases
        aliases = {
            "mindmap": "mind_map",
        }

        return aliases.get(v_str, v_str)

    @model_validator(mode="after")
    def validate_prompt_or_dimension(self):
        """Allow empty prompt only when dimension-only mode (fixed_dimension or dimension_only_mode)."""
        prompt_empty = not (self.prompt or "").strip()
        has_fixed_dimension = self.fixed_dimension and str(self.fixed_dimension).strip()
        dimension_only_mode = self.dimension_only_mode is True
        has_expand_branch = bool((self.expand_branch or "").strip())

        if prompt_empty and not (has_fixed_dimension or dimension_only_mode or has_expand_branch):
            raise ValueError("Prompt is required unless fixed_dimension or dimension_only_mode is provided")
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "prompt": "生成关于光合作用的概念图",
                "diagram_type": "concept_map",
                "language": "zh",
                "llm": "express",
            }
        }
    )


class EnhanceRequest(BaseModel):
    """Request model for /api/enhance endpoint"""

    diagram_data: Dict[str, Any] = Field(..., description="Current diagram data to enhance")
    diagram_type: DiagramType = Field(..., description="Type of diagram")
    enhancement_type: str = Field(..., description="Type of enhancement to apply")
    language: str = Field("zh", description="Language code for enhancement")
    llm: LLMModel = Field(LLMModel.EXPRESS, description="LLM model to use")

    @field_validator("language")
    @classmethod
    def validate_enhance_language(cls, value: str) -> str:
        """Reject unknown generation language codes."""
        return _validate_prompt_output_language(value)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "diagram_data": {"topic": "Example"},
                "diagram_type": "bubble_map",
                "enhancement_type": "expand",
                "language": "zh",
                "llm": "express",
            }
        }
    )


class ExportPNGRequest(BaseModel):
    """Request model for /api/export_png endpoint"""

    diagram_data: Dict[str, Any] = Field(..., description="Diagram data to export as PNG")
    diagram_type: DiagramType = Field(..., description="Type of diagram")
    width: Optional[int] = Field(1200, ge=400, le=4000, description="PNG width in pixels")
    height: Optional[int] = Field(800, ge=300, le=3000, description="PNG height in pixels")
    scale: Optional[int] = Field(2, ge=1, le=4, description="Scale factor for high-DPI displays")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "diagram_data": {"topic": "Example"},
                "diagram_type": "bubble_map",
                "width": 1200,
                "height": 800,
                "scale": 2,
            }
        }
    )


class GeneratePNGRequest(BaseModel):
    """Request model for /api/generate_png endpoint - direct PNG from prompt"""

    prompt: str = Field(..., min_length=1, description="Natural language description of diagram")
    language: str = Field("zh", description="Language code for diagram text (prompt output registry)")
    llm: Optional[LLMModel] = Field(LLMModel.EXPRESS, description="LLM model to use for generation")
    diagram_type: Optional[DiagramType] = Field(None, description="Force specific diagram type")
    dimension_preference: Optional[str] = Field(None, description="Dimension preference hint")
    width: Optional[int] = Field(1200, ge=400, le=4000, description="PNG width in pixels")
    height: Optional[int] = Field(800, ge=300, le=3000, description="PNG height in pixels")
    scale: Optional[int] = Field(2, ge=1, le=4, description="Scale factor for high-DPI")

    @field_validator("language")
    @classmethod
    def validate_generate_png_language(cls, value: str) -> str:
        """Reject unknown generation language codes."""
        return _validate_prompt_output_language(value)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "prompt": "Create a mind map about machine learning",
                "language": "en",
                "llm": "express",
                "width": 1200,
                "height": 800,
            }
        }
    )


class GenerateDingTalkRequest(BaseModel):
    """Request model for /api/generate_dingtalk endpoint"""

    prompt: str = Field(..., min_length=1, description="Natural language description")
    language: str = Field(
        "zh",
        description="Language code or English name (prompt output registry); blank means zh",
    )
    llm: Optional[LLMModel] = Field(LLMModel.EXPRESS, description="LLM model to use")
    diagram_type: Optional[DiagramType] = Field(None, description="Force specific diagram type")
    dimension_preference: Optional[str] = Field(None, description="Dimension preference hint")
    dify_user_id: Optional[str] = Field(
        None,
        max_length=256,
        description="Dify sys.user_id fallback when X-MG-Dify-User header unavailable",
    )
    mg_dify_user: Optional[str] = Field(
        None,
        max_length=256,
        description="Same as dify_user_id; use {{inputs.mg_dify_user}} from MindMate/MindBot stream inputs",
    )
    conversation_id: Optional[str] = Field(
        None,
        max_length=100,
        description="Optional Dify sys.conversation_id for logging and correlation",
    )
    mg_conversation_id: Optional[str] = Field(
        None,
        max_length=100,
        description="Same as conversation_id; use {{inputs.mg_conversation_id}} from MindBot/MindMate inputs",
    )

    @field_validator("language")
    @classmethod
    def validate_dingtalk_language(cls, value: str) -> str:
        """Normalize the Dify language name to a registry code."""
        return _validate_dify_output_language(value)

    model_config = ConfigDict(json_schema_extra={"example": {"prompt": "比较猫和狗", "language": "zh"}})


class WebContentGenerateRequest(BaseModel):
    """Request model for /api/generate_from_web_content — mind map from page text."""

    page_content: str = Field(
        ...,
        min_length=1,
        max_length=DOC_SUMMARY_MAX_INPUT_CHARS,
        description="Extracted page text (plain or markdown)",
    )
    content_format: Literal["text/plain", "text/markdown"] = Field(
        default="text/plain",
        description="Whether page_content is plain text or markdown",
    )
    page_title: Optional[str] = Field(default=None, max_length=500, description="Document title if available")
    page_url: Optional[str] = Field(default=None, max_length=500, description="Page URL if available")
    language: str = Field(
        default="zh",
        description="Language code for prompts and output (prompt output registry)",
    )
    diagram_type: Optional[str] = Field(
        default=None,
        max_length=40,
        description="Open canvas type. Omitted requests still generate a mind map.",
    )

    @field_validator("language")
    @classmethod
    def validate_web_content_language(cls, value: str) -> str:
        """Reject unknown generation language codes."""
        return _validate_prompt_output_language(value)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "page_content": "# Article\n\nParagraph...",
                "content_format": "text/markdown",
                "page_title": "Example",
                "page_url": "https://example.com/page",
                "language": "zh",
            }
        }
    )


class WebContentMindmapPngRequest(WebContentGenerateRequest):
    """Request for /api/web_content_mindmap_png — generate mind map and return PNG bytes."""

    width: Optional[int] = Field(1200, ge=400, le=4000, description="PNG width in pixels")
    height: Optional[int] = Field(800, ge=300, le=3000, description="PNG height in pixels")
    source_kind: Literal["web", "video"] = Field(
        "web",
        description="web is a page extract. video is a soundtrack transcript stored as a document.",
    )


class CanvasDocumentMindmapRequest(BaseModel):
    """Canvas document summary panel — text paste, local file, or web URL fetch."""

    page_content: str = Field(
        default="",
        max_length=DOC_SUMMARY_MAX_INPUT_CHARS,
        description="Document or pasted text",
    )
    content_format: Literal["text/plain", "text/markdown"] = Field(
        default="text/plain",
        description="Whether page_content is plain text or markdown",
    )
    page_title: Optional[str] = Field(default=None, max_length=500, description="Document title if available")
    page_url: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Fetch page text from URL when content empty",
    )
    language: str = Field(
        default="zh",
        description="Language code for prompts and output (prompt output registry)",
    )
    diagram_type: Optional[str] = Field(
        default=None,
        max_length=40,
        description="Open canvas type. Omitted requests still generate a mind map.",
    )

    @field_validator("language")
    @classmethod
    def validate_canvas_document_language(cls, value: str) -> str:
        """Reject unknown generation language codes."""
        return _validate_prompt_output_language(value)

    @model_validator(mode="after")
    def require_content_or_url(self) -> "CanvasDocumentMindmapRequest":
        """Require pasted/uploaded text or a URL to fetch."""
        has_content = bool((self.page_content or "").strip())
        has_url = bool((self.page_url or "").strip())
        if not has_content and not has_url:
            raise ValueError("Either page_content or page_url is required")
        return self


class GenerateMindmapFromPackageRequest(BaseModel):
    """Generate mind map from a Document Summary package corpus (RAG-backed)."""

    diagram_id: Optional[str] = Field(default=None, max_length=36)
    package_id: Optional[int] = Field(default=None, ge=1)
    topic_hint: Optional[str] = Field(default=None, max_length=500)
    language: str = Field(default="zh")
    generation_instructions: Optional[str] = Field(
        default=None,
        max_length=5000,
        description="Optional mind-map audience / content-expertise instructions",
    )
    diagram_type: Optional[str] = Field(
        default=None,
        max_length=40,
        description="Open canvas type. Omitted requests still generate a mind map.",
    )

    @field_validator("language")
    @classmethod
    def validate_package_generate_language(cls, value: str) -> str:
        """Reject unknown generation language codes."""
        return _validate_prompt_output_language(value)

    @model_validator(mode="after")
    def require_scope(self) -> "GenerateMindmapFromPackageRequest":
        """Require either diagram_id or package_id for corpus scope."""
        if not self.diagram_id and not self.package_id:
            raise ValueError("Either diagram_id or package_id is required")
        return self


class DiagramCreateRequest(BaseModel):
    """Request model for creating a new diagram"""

    title: str = Field(..., min_length=1, max_length=200, description="Diagram title")
    diagram_type: str = Field(..., description="Type of diagram (e.g., 'mind_map', 'concept_map')")
    spec: Dict[str, Any] = Field(..., description="Diagram specification as JSON")
    language: str = Field("zh", description="Language code (zh or en)")
    # Max ~100KB base64 thumbnail (150000 chars = ~112KB decoded)
    thumbnail: Optional[str] = Field(
        None,
        max_length=150000,
        description="Base64 encoded thumbnail image (max ~100KB)",
    )
    source_channel: Optional[str] = Field(
        None,
        max_length=32,
        description="Provenance channel (mindgraph, mindmate, or voice_notes)",
    )

    @field_validator("language")
    @classmethod
    def validate_language(cls, value: str) -> str:
        """Reject unknown generation language codes."""
        return _validate_prompt_output_language(value)

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "My Mind Map",
                "diagram_type": "mind_map",
                "spec": {"topic": "Central Topic", "children": []},
                "language": "zh",
            }
        }
    )


class DiagramKnowledgePackageRequest(BaseModel):
    """Link or clear the personal-knowledge folder for one diagram."""

    package_id: Optional[int] = Field(
        None,
        description="Owned knowledge_space folder with a completed file, or null to clear.",
    )


class DiagramUpdateRequest(BaseModel):
    """Request model for updating an existing diagram"""

    title: Optional[str] = Field(None, min_length=1, max_length=200, description="New diagram title")
    spec: Optional[Dict[str, Any]] = Field(None, description="Updated diagram specification")
    # Max ~100KB base64 thumbnail (150000 chars = ~112KB decoded)
    thumbnail: Optional[str] = Field(
        None,
        max_length=150000,
        description="Base64 encoded thumbnail image (max ~100KB)",
    )
    edit_count: Optional[int] = Field(
        None,
        ge=0,
        le=1000,
        description="Number of content edits (add/delete/change nodes) since last save",
    )
    if_updated_at: Optional[datetime] = Field(
        None,
        description="If set, update only when the stored updated_at matches (optimistic concurrency).",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "Updated Title",
                "spec": {"topic": "Updated Topic", "children": []},
            }
        }
    )


class DiagramFolderCreateRequest(BaseModel):
    """Request model for creating a diagram archive folder."""

    name: str = Field(..., min_length=1, max_length=100, description="Folder name")
    style: Literal["blue", "orange", "green", "purple", "teal"] = Field(
        default="blue",
        description="Folder artwork color",
    )


class DiagramFolderUpdateRequest(BaseModel):
    """Request model for renaming a diagram archive folder or changing its artwork."""

    name: Optional[str] = Field(None, min_length=1, max_length=100, description="New folder name")
    style: Optional[Literal["blue", "orange", "green", "purple", "teal"]] = Field(
        None,
        description="Folder artwork color",
    )

    @model_validator(mode="after")
    def require_name_or_style(self) -> "DiagramFolderUpdateRequest":
        """Reject an empty patch."""
        if self.name is None and self.style is None:
            raise ValueError("name or style is required")
        return self


class DiagramMoveFolderRequest(BaseModel):
    """Move a diagram into a folder (or back to uncategorized)."""

    folder_id: Optional[str] = Field(
        None,
        description="Target folder UUID; null removes from folder",
    )


class FocusQuestionReviewRequest(BaseModel):
    """Request for AI validation and refinement of a concept-map focus question."""

    question: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="User's proposed focus question for the concept map",
    )
    language: str = Field(
        default="zh",
        description="Response language: zh or en",
    )

    @field_validator("language")
    @classmethod
    def normalize_language(cls, value: str) -> str:
        """Map focus-question review language to a supported generation code."""
        return _coerce_prompt_output_language(value)


class FocusQuestionSuggestionsRequest(BaseModel):
    """Request for streaming / batch focus-question suggestions (separate from validation)."""

    question: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="User's proposed focus question",
    )
    language: str = Field(default="zh", description="zh or en")
    avoid: Optional[List[str]] = Field(
        default=None,
        description="Previously shown suggestions to avoid repeating",
    )

    @field_validator("language")
    @classmethod
    def normalize_language_suggestions(cls, value: str) -> str:
        """Map suggestion request language to a supported generation code."""
        return _coerce_prompt_output_language(value)

    @field_validator("avoid")
    @classmethod
    def cap_avoid_list(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        """Limit list size and string length."""
        if not value:
            return value
        out: List[str] = []
        for item in value[:80]:
            s = str(item).strip()
            if s and len(s) <= 400:
                out.append(s)
        return out or None


class RootConceptGenerateRequest(BaseModel):
    """Derive a Novak-style root concept from the concept-map focus question (Tab on root concept node)."""

    question: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="Focus question (topic) text",
    )
    language: str = Field(default="zh", description="zh or en")

    @field_validator("language")
    @classmethod
    def normalize_language_root_concept(cls, value: str) -> str:
        """Map root-concept generation language to a supported generation code."""
        return _coerce_prompt_output_language(value)


class RootConceptSuggestionsRequest(BaseModel):
    """Streaming root-concept suggestions (3 models, 5 strings each per wave)."""

    question: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="Focus question (topic) text",
    )
    language: str = Field(default="zh", description="zh or en")
    avoid: Optional[List[str]] = Field(
        default=None,
        description="Previously shown root suggestions to avoid repeating",
    )

    @field_validator("language")
    @classmethod
    def normalize_language_root_suggestions(cls, value: str) -> str:
        """Map root-concept suggestion language to a supported generation code."""
        return _coerce_prompt_output_language(value)

    @field_validator("avoid")
    @classmethod
    def cap_avoid_list_root(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        """Limit list size and string length."""
        if not value:
            return value
        out: List[str] = []
        for item in value[:80]:
            s = str(item).strip()
            if s and len(s) <= 400:
                out.append(s)
        return out or None


class WorkshopStartRequest(BaseModel):
    """Optional body for POST /api/diagrams/{id}/workshop/start."""

    visibility: str = Field(
        default="organization",
        description="organization (校内) or network (共同)",
    )
    duration: str = Field(
        default="today",
        description="Session window: 1h | today | 2d (allowed set depends on visibility)",
    )
    org_id: Optional[int] = Field(
        default=None,
        description=(
            "Target organization ID for the session registry. "
            "Required when the host has no organization_id (admin/superuser accounts). "
            "Ignored if the host already has an organization_id."
        ),
    )

    @field_validator("visibility")
    @classmethod
    def validate_workshop_visibility(cls, value: str) -> str:
        """Allow only organization or network."""
        if value not in ("organization", "network"):
            raise ValueError("visibility must be organization or network")
        return value

    @field_validator("duration")
    @classmethod
    def validate_workshop_duration(cls, value: str) -> str:
        """Allow only known preset keys."""
        if value not in ("1h", "today", "2d"):
            raise ValueError("duration must be 1h, today, or 2d")
        return value


class WorkshopJoinOrganizationRequest(BaseModel):
    """Body for POST /api/workshop/join-organization (校内 join by diagram)."""

    diagram_id: str = Field(..., min_length=10, max_length=40)


class SnapshotTakeRequest(BaseModel):
    """Request body for POST /api/diagrams/{id}/snapshots."""

    spec: Dict[str, Any] = Field(..., description="Diagram specification to snapshot (llm_results excluded)")

    model_config = ConfigDict(json_schema_extra={"example": {"spec": {"topic": "Central Topic", "children": []}}})


class SnapshotRenameRequest(BaseModel):
    """Request body for PATCH /api/diagrams/{id}/snapshots/{version_number}."""

    title: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="User-facing snapshot label",
    )

    model_config = ConfigDict(json_schema_extra={"example": {"title": "Draft before review"}})
