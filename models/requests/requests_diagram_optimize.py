"""
Request model for canvas one-click diagram optimize.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

DIAGRAM_OPTIMIZE_MODEL = "qwen3.8-flash"

OptimizePolicy = Literal["structure", "content"]


class OptimizeDiagramConstraints(BaseModel):
    """Teacher-facing limits that keep the model on the original diagram."""

    lock_theme: bool = Field(default=True, description="Stay inside the original topic")
    lock_framework: bool = Field(default=True, description="Keep the original first-level frame")
    keep_existing_nodes: bool = Field(
        default=True,
        description="Do not add or delete nodes; wording may still be revised",
    )
    lock_knowledge: bool = Field(
        default=True,
        description="Do not add facts, data, or examples absent from the original map",
    )


def default_optimize_constraints() -> OptimizeDiagramConstraints:
    """Default content-optimize limits: theme, frame, and no extra nodes."""
    return OptimizeDiagramConstraints()


class OptimizeDiagramRequest(BaseModel):
    """Request body for POST /api/canvas/optimize_diagram."""

    spec: dict[str, Any] = Field(..., description="Current canvas diagram spec")
    diagram_type: str = Field(..., min_length=2, max_length=40)
    policy: OptimizePolicy = Field(
        ...,
        description="structure: reorder and simplify; content: rewrite with constraints",
    )
    constraints: OptimizeDiagramConstraints = Field(default_factory=default_optimize_constraints)
    diagram_id: Optional[str] = Field(
        None,
        description="Saved diagram id for collaboration owner checks",
    )
    language: Optional[str] = Field(None, max_length=16, description="Output language code")

    @field_validator("diagram_type")
    @classmethod
    def normalize_diagram_type(cls, value: str) -> str:
        """Strip and keep a non-empty diagram type slug."""
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("diagram_type must not be empty")
        return cleaned

    @model_validator(mode="after")
    def require_content_constraints(self) -> "OptimizeDiagramRequest":
        """Content optimize must keep at least one original-diagram constraint."""
        if self.policy != "content":
            return self
        flags = self.constraints
        if flags.lock_theme or flags.lock_framework or flags.keep_existing_nodes or flags.lock_knowledge:
            return self
        raise ValueError("content optimize requires at least one constraint")
