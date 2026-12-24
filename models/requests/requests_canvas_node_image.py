"""Request model for canvas node image generation."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator

from utils.prompt_output_languages import is_prompt_output_language

CANVAS_NODE_IMAGE_MODEL = "qwen-image-3.0"
CANVAS_NODE_IMAGE_SIZE = "1024*1024"
CANVAS_NODE_IMAGE_MAX_PROMPT = 2000


class GenerateCanvasNodeImageRequest(BaseModel):
    """Request model for POST /api/canvas/generate_node_image."""

    prompt: str = Field(
        ...,
        min_length=1,
        max_length=CANVAS_NODE_IMAGE_MAX_PROMPT,
        description="Image prompt, usually prefilled from diagram context",
    )
    language: str = Field("zh", description="Language code for notices / tracking")
    diagram_id: Optional[str] = Field(None, max_length=36, description="Saved diagram id")
    diagram_type: Optional[str] = Field(None, max_length=40, description="Canvas diagram type")
    node_id: Optional[str] = Field(None, max_length=80, description="Target node id")
    node_label: Optional[str] = Field(None, max_length=200, description="Target node label")

    @field_validator("language")
    @classmethod
    def validate_language(cls, value: str) -> str:
        """Reject unknown generation language codes."""
        cleaned = (value or "zh").strip() or "zh"
        if not is_prompt_output_language(cleaned):
            raise ValueError("Language must be a supported generation language code")
        return cleaned

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, value: str) -> str:
        """Require a non-empty prompt after trimming."""
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("Prompt is required")
        return cleaned
