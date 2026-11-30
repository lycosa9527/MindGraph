"""Save a clipped page image as a library diagram.

Uses the same vision diagram reader as the canvas Image / hand-drawn import,
then creates a new library row.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from services.diagram.generation_library_save import SAVE_LIMIT_REACHED, try_save_diagram_to_library
from services.knowledge.vision_diagram import detect_and_rebuild_diagram_from_image
from services.knowledge.vision_mindmap import VISION_MINDMAP_CALL_ERRORS
from services.monitoring.module_activity import schedule_module_activity

logger = logging.getLogger(__name__)

MAX_CAPTURE_IMAGE_BYTES = 10 * 1024 * 1024

_ALLOWED_IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
_SUFFIX_TO_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
# Library rows from web capture use the same slug as generated mind maps.
_LIBRARY_DIAGRAM_TYPE = {"mindmap": "mind_map"}


class CapturedDiagramImportError(Exception):
    """A clipped image could not become a library diagram."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class CapturedDiagramRequest:
    """One clipped image plus the signed-in user it should be saved for."""

    user_id: int
    organization_id: Optional[int]
    image_bytes: bytes
    mime_type: str
    language: str
    page_title: str
    page_url: str
    http_request_id: Optional[str]


def normalize_capture_image_mime(content_type: str, filename: str) -> str:
    """Return a supported image mime, or empty when the upload is not one."""
    raw_type = (content_type or "").split(";", 1)[0].strip().lower()
    if raw_type == "image/jpg":
        raw_type = "image/jpeg"
    if raw_type in _ALLOWED_IMAGE_TYPES:
        return raw_type
    suffix = ""
    dot = (filename or "").rfind(".")
    if dot >= 0:
        suffix = filename[dot:].lower()
    return _SUFFIX_TO_MIME.get(suffix, "")


def _library_diagram_type(diagram_type: str) -> str:
    """Map the vision slug onto the slug stored in the library."""
    return _LIBRARY_DIAGRAM_TYPE.get(diagram_type, diagram_type)


def _vision_failure_code(exc: Exception) -> str:
    """Separate a missing DashScope key from a transient vision failure."""
    text = str(exc)
    if "401" in text or "Unauthorized" in text or "API key" in text:
        return "vision_unauthorized"
    return "vision_failed"


async def import_captured_diagram(request: CapturedDiagramRequest) -> dict[str, object]:
    """Recognize the clipped picture and save it as a new library diagram."""
    if not request.image_bytes:
        raise CapturedDiagramImportError("empty_image")
    if request.mime_type not in _ALLOWED_IMAGE_TYPES:
        raise CapturedDiagramImportError("unsupported_image")

    language = (request.language or "zh").strip()[:16] or "zh"
    try:
        vision = await detect_and_rebuild_diagram_from_image(
            request.image_bytes,
            mime_type=request.mime_type,
            language=language,
        )
    except ValueError as exc:
        logger.warning(
            "[ExtensionCapture] vision config failed user=%s: %s",
            request.user_id,
            exc,
        )
        raise CapturedDiagramImportError(_vision_failure_code(exc)) from exc
    except VISION_MINDMAP_CALL_ERRORS as exc:
        logger.warning(
            "[ExtensionCapture] vision failed user=%s: %s",
            request.user_id,
            exc,
        )
        raise CapturedDiagramImportError("vision_failed") from exc

    spec = vision.spec
    if not vision.recognized or spec is None or not vision.diagram_type:
        logger.info(
            "[ExtensionCapture] not a diagram user=%s confidence=%s reason=%s",
            request.user_id,
            vision.confidence,
            vision.reason,
        )
        raise CapturedDiagramImportError("not_a_diagram")

    title = (vision.topic or request.page_title or "Diagram").strip()[:200] or "Diagram"
    diagram_type = _library_diagram_type(vision.diagram_type)
    diagram_id = await try_save_diagram_to_library(
        request.user_id,
        title=title,
        diagram_type=diagram_type,
        spec=spec,
        language=language,
        organization_id=request.organization_id,
        http_request_id=request.http_request_id,
        log_prefix="extension_capture",
        source_channel="mindgraph",
    )
    if diagram_id == SAVE_LIMIT_REACHED:
        raise CapturedDiagramImportError("library_full")
    if not diagram_id:
        raise CapturedDiagramImportError("save_failed")

    schedule_module_activity(
        user_id=request.user_id,
        organization_id=request.organization_id,
        module="canvas",
        redis_activity_type="diagram_generation",
        details={"endpoint": "extension_import_captured_diagram", "diagram_type": diagram_type},
        detail=f"extension_capture {title}",
        usage_source="mindgraph",
        usage_action="diagram_generate",
        title=title,
        prompt_preview=title,
        diagram_type=diagram_type,
        diagram_id=diagram_id,
    )
    return {
        "success": True,
        "diagram_id": diagram_id,
        "diagram_type": diagram_type,
        "topic": vision.topic or title,
        "title": title,
    }
