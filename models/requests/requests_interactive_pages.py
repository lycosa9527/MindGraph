"""Wire models for turning an existing diagram into interactive teaching slides."""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from models.common import CANVAS_LLM_MODEL_KEYS, canonical_canvas_llm_model
from services.features.teaching_workspace import ITEM_PATTERN


def _canvas_model(value: str) -> str:
    """Accept only the canvas menu keys, including the school override."""
    if value not in CANVAS_LLM_MODEL_KEYS:
        raise ValueError("Unsupported model")
    return canonical_canvas_llm_model(value)


CanvasModel = Annotated[str, AfterValidator(_canvas_model)]


class InteractivePageRequest(BaseModel):
    """Only the diagram outline and presentation preferences go to the planner."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(max_length=200)
    outline: str = Field(max_length=20_000, pattern=r"\S")
    language: str = Field(max_length=32)
    skill: str = Field(max_length=24_000)
    instruction: str = Field(max_length=2_000)
    previous: str = Field(default="", max_length=12_000)
    model: CanvasModel = "qwen3.8-flash"


class InteractivePageHtmlRequest(BaseModel):
    """Prompt, source text and skill instructions for one interactive HTML page."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(max_length=200)
    outline: str = Field(max_length=20_000, pattern=r"\S")
    language: str = Field(max_length=32)
    skill: str = Field(max_length=24_000)
    instruction: str = Field(max_length=2_000)
    previous: str = Field(default="", max_length=180_000)
    model: CanvasModel = "qwen3.8-flash"
    has_diagram: bool = Field(default=False, strict=True)
    skill_ids: list[Annotated[str, Field(pattern=ITEM_PATTERN)]] = Field(default_factory=list, max_length=3)
    session_id: str | None = Field(default=None, pattern=ITEM_PATTERN)


class InteractivePageHtml(BaseModel):
    """One self-contained page the teacher can preview, download and publish."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    html: str = Field(min_length=1, max_length=180_000)
    tokens: int | None = Field(default=None, gt=0)


def _plain_text(value: str) -> str:
    """Reject markup, code fences and script URLs in model-authored copy."""
    if re.search(r"```|</?[a-z][^>]*>|<!--|javascript\s*:|data\s*:\s*text/html", value, re.IGNORECASE):
        raise ValueError("Expected plain slide text")
    return value


SlideText = Annotated[str, StringConstraints(strip_whitespace=True), AfterValidator(_plain_text)]
NonemptyText = Annotated[SlideText, Field(min_length=1)]
HexColor = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


class SlidePalette(BaseModel):
    """Optional complete palette; arbitrary CSS is not supported."""

    model_config = ConfigDict(extra="forbid")

    primary: HexColor
    accent: HexColor
    background: HexColor
    text: HexColor


class ContentSlide(BaseModel):
    """A content slide, with answers in items for the question layout."""

    model_config = ConfigDict(extra="forbid")

    layout: Literal["cards", "steps", "compare", "question", "spotlight"]
    title: NonemptyText
    items: list[NonemptyText] = Field(min_length=1, max_length=6)
    notes: SlideText


class InteractivePagePlan(BaseModel):
    """Validated presentation data; the client adds the cover and original canvas."""

    model_config = ConfigDict(extra="forbid")

    title: NonemptyText
    subtitle: SlideText
    slides: list[ContentSlide] = Field(min_length=1, max_length=16)
    palette: SlidePalette | None = None
