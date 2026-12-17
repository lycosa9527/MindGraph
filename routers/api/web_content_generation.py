"""Web content mind map generation API (Chrome extension and API clients).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import logging
import tempfile
from pathlib import Path
from typing import Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from agents.mind_maps.mind_map_agent import MindMapAgent
from agents.mind_maps.web_content_mind_map_agent import WebContentMindMapAgent
from config.database import get_async_db
from config.settings import config
from models import (
    CanvasDocumentMindmapRequest,
    GenerateMindmapFromPackageRequest,
    Messages,
    WebContentGenerateRequest,
    WebContentMindmapPngRequest,
    get_request_language,
)
from models.domain.auth import User
from routers.api.helpers import check_endpoint_rate_limit, get_rate_limit_identifier
from routers.api.vueflow_screenshot import DiagramScreenshotError, capture_diagram_screenshot
from services.infrastructure.http.error_handler import LLMContentFilterError, LLMServiceError
from services.infrastructure.http.llm_http_errors import (
    is_llm_content_filter_detail,
    is_user_llm_limit_error,
    raise_http_for_llm_error,
)
from services.diagram.content_diagram_generate import (
    generate_non_mindmap_from_content,
    resolve_content_diagram_slug,
)
from services.features.voice_notes_markdown import strip_voice_notes_markdown_meta
from services.knowledge.document_processor import DocumentProcessor
from services.knowledge.doc_summary_ingest import DocSummaryIngestService
from services.knowledge.doc_summary_limits import (
    DOC_SUMMARY_MAX_INPUT_CHARS,
    DocSummaryContentTooLongError,
    DocSummaryStorageConflictError,
    content_exceeds_model_input,
    content_too_long_detail,
    storage_conflict_detail,
)
from services.knowledge.extension_video_lesson import video_mindmap_binding
from services.knowledge.vision_mindmap import (
    VISION_MINDMAP_CALL_ERRORS,
    detect_and_rebuild_mindmap_from_image,
)
from services.knowledge.vision_mindmap_apply import apply_rebuilt_mindmap_to_library
from services.knowledge.knowledge_package_service import KnowledgePackageService
from services.knowledge.package_rag_context import (
    resolve_package_context_for_scope,
)
from services.knowledge.package_rag_scope import (
    resolve_diagram_rag_scope,
    resolve_package_rag_scope_by_id,
)
from services.knowledge.url_page_fetch import fetch_url_page_text as _fetch_url_page_text
from services.learning_space.ai_gate import assert_student_ai_capability
from services.admin.user_usage_activity import schedule_user_usage_activity
from services.monitoring.module_activity import schedule_module_activity, track_module_activity
from services.redis.cache.redis_diagram_cache import get_diagram_cache
from services.utils.error_types import (
    DATABASE_ERRORS,
    LLM_PIPELINE_ERRORS,
    REDIS_ERRORS,
)
from utils.auth import get_current_user, get_current_user_or_api_key
from utils.chinese_language_policy import coerce_generation_language, guard_user_visible
from utils.auth.mg_client import (
    MG_CLIENT_UNSPECIFIED,
    client_source_from_request,
    mg_client_display_label,
)
from utils.auth.school_tier import (
    TIER_FEATURE_CHROME_EXTENSION,
    assert_user_has_school_tier_feature,
)
from utils.db.session_open import actor_rls_session, user_rls_session

logger = logging.getLogger(__name__)

_DOC_SUMMARY_WEB_PERSIST_ERRORS: tuple[type[BaseException], ...] = (
    ValueError,
    DocSummaryContentTooLongError,
    RuntimeError,
    *DATABASE_ERRORS,
    *REDIS_ERRORS,
)

router = APIRouter(tags=["api"])

_SAVE_LIMIT_REACHED = "__limit_reached__"
_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_DOC_BYTES = 20 * 1024 * 1024
_ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
_ALLOWED_DOC_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _image_content_type(upload: UploadFile) -> str:
    """Normalize upload content type; infer from filename when missing."""
    raw_type = (upload.content_type or "").strip().lower()
    if raw_type == "image/jpg":
        raw_type = "image/jpeg"
    if raw_type in _ALLOWED_IMAGE_TYPES:
        return raw_type
    suffix = Path(upload.filename or "").suffix.lower()
    by_suffix = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    return by_suffix.get(suffix, "")


async def _resolve_canvas_page_content(req: CanvasDocumentMindmapRequest) -> Tuple[str, Optional[str], Optional[str]]:
    """Resolve text content from paste/upload or by fetching a URL."""
    content = (req.page_content or "").strip()
    title = req.page_title
    page_url = (req.page_url or "").strip() or None

    if content:
        return content, title, page_url

    if page_url:
        fetched_content, fetched_title = await _fetch_url_page_text(page_url)
        return fetched_content, fetched_title or title, page_url

    raise HTTPException(status_code=400, detail="Either page_content or page_url is required")


async def _generate_mindmap_from_resolved_content(
    *,
    page_content: str,
    language: str,
    content_format: str,
    page_title: Optional[str],
    page_url: Optional[str],
    request: Request,
    current_user: Optional[User],
    endpoint_path: str,
    rate_limit_key: str,
    require_chrome_tier: bool,
    source_kind: str = "web",
    generation_instructions: Optional[str] = None,
    diagram_type: Optional[str] = None,
    topic_hint: Optional[str] = None,
) -> dict:
    """Shared generation from resolved extracted text for the requested diagram type."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(rate_limit_key, identifier, max_requests=100, window_seconds=60)
    language = coerce_generation_language(
        language,
        page_content,
        page_title or "",
        generation_instructions or "",
    )

    accept_language = request.headers.get("Accept-Language", "")
    lang = get_request_language(None, accept_language)

    if require_chrome_tier and current_user is not None:
        async with actor_rls_session(current_user) as db:
            await assert_user_has_school_tier_feature(
                db,
                current_user,
                TIER_FEATURE_CHROME_EXTENSION,
                lang,
            )

    user_id = current_user.id if current_user and hasattr(current_user, "id") else None
    organization_id = (
        getattr(current_user, "organization_id", None) if current_user and hasattr(current_user, "id") else None
    )

    http_request_id = _sanitize_correlation_header(request.headers.get("X-Request-Id"))
    try:
        content_slug = resolve_content_diagram_slug(diagram_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Unsupported diagram type") from exc

    kind = source_kind if source_kind in ("web", "document") else "web"
    cleaned = strip_voice_notes_markdown_meta(page_content).strip()
    try:
        if content_slug == "mindmap":
            agent = WebContentMindMapAgent(model="express")
            result = await agent.generate_from_page_content(
                page_content=cleaned,
                language=language,
                content_format=content_format,
                page_title=page_title,
                page_url=page_url,
                user_id=user_id,
                organization_id=organization_id,
                request_type="diagram_generation",
                endpoint_path=endpoint_path,
                http_request_id=http_request_id,
                source_kind=kind,
                generation_instructions=generation_instructions,
            )
        else:
            result = await generate_non_mindmap_from_content(
                diagram_type=content_slug,
                page_content=cleaned,
                language=language,
                page_title=page_title,
                topic_hint=topic_hint,
                user_id=user_id,
                organization_id=organization_id,
                endpoint_path=endpoint_path,
                generation_instructions=generation_instructions,
            )
    except LLMServiceError as exc:
        if isinstance(exc, LLMContentFilterError):
            logger.warning(
                "[ContentMindMap] content filter endpoint=%s user=%s: %s",
                endpoint_path,
                user_id,
                exc,
            )
        elif is_user_llm_limit_error(exc):
            logger.info(
                "[ContentMindMap] user limit endpoint=%s user=%s: %s",
                endpoint_path,
                user_id,
                exc,
            )
        else:
            logger.error(
                "[ContentMindMap] LLM error endpoint=%s user=%s: %s",
                endpoint_path,
                user_id,
                exc,
            )
        raise_http_for_llm_error(exc)

    if not result.get("success"):
        detail = result.get("error") or "Generation failed"
        if is_llm_content_filter_detail(detail):
            raise_http_for_llm_error(LLMContentFilterError(str(detail)))
        raise HTTPException(status_code=500, detail=detail)

    if user_id:
        title_preview = (page_title or page_url or "").strip()[:200] or None
        schedule_module_activity(
            user_id=int(user_id),
            organization_id=organization_id,
            module="canvas",
            redis_activity_type="diagram_generation",
            request=request,
            details={
                "endpoint": endpoint_path,
                "diagram_type": "mind_map" if content_slug == "mindmap" else content_slug,
            },
            detail=f"package_mindmap {title_preview or '-'}",
            usage_source="mindgraph",
            usage_action="diagram_generate",
            title=title_preview,
            prompt_preview=title_preview or endpoint_path,
            diagram_type="mind_map" if content_slug == "mindmap" else content_slug,
        )

    return guard_user_visible(result)


async def _try_save_to_library(
    user_id: Optional[int],
    title: str,
    diagram_data: dict,
    language: str,
    http_request_id: Optional[str],
    organization_id: Optional[int] = None,
    source_channel: Optional[str] = None,
) -> Optional[str]:
    """Save generated spec to the user's diagram library.

    Returns the new diagram ID on success, _SAVE_LIMIT_REACHED when the user
    has hit their quota, or None for anonymous users or on transient failures.
    Never raises so it is safe to run concurrently with screenshot capture via
    asyncio.gather.
    """
    if user_id is None:
        return None
    try:
        cache = get_diagram_cache()
        save_ok, new_id, save_err = await cache.save_diagram(
            user_id=user_id,
            diagram_id=None,
            title=title,
            diagram_type="mind_map",
            spec=diagram_data,
            language=language,
            thumbnail=None,
            organization_id=organization_id,
            source_channel=source_channel,
        )
        if save_ok and new_id:
            return str(new_id)
        if "limit reached" in (save_err or "").lower():
            logger.info(
                "web_content_mindmap_png: library full user=%s request_id=%s",
                user_id,
                http_request_id or "none",
            )
            return _SAVE_LIMIT_REACHED
        logger.warning(
            "web_content_mindmap_png: library save failed user=%s request_id=%s: %s",
            user_id,
            http_request_id or "none",
            save_err,
        )
        return None
    except REDIS_ERRORS as save_exc:
        logger.warning(
            "web_content_mindmap_png: library save error user=%s request_id=%s: %s",
            user_id,
            http_request_id or "none",
            save_exc,
        )
        return None


async def persist_doc_summary_web_extract_for_diagram(
    *,
    user_id: int,
    diagram_id: str,
    page_content: str,
    page_title: Optional[str],
    page_url: Optional[str],
    language: Optional[str],
    http_request_id: Optional[str],
    source_kind: str = "web",
) -> None:
    """Bind the mind map source to the diagram's Document Summary session.

    A page stays a web extract. A video transcript is stored as a document.
    Best-effort: a store failure does not fail the PNG response.
    """
    text = (page_content or "").strip()
    if not text or not diagram_id:
        return

    kind = "video" if source_kind == "video" else "web"
    title = (page_title or "").strip() or ("视频转写" if kind == "video" else "web")
    try:
        async with user_rls_session(user_id) as db:
            packages = KnowledgePackageService(db, user_id)
            package = await packages.ensure_doc_summary_session(
                diagram_id=diagram_id,
                diagram_title=title,
                create_if_missing=True,
            )
            ingest = DocSummaryIngestService(db, user_id)
            await ingest.ingest_text(
                package_id=package.id,
                content=text,
                title=title,
                source_kind=kind,
                page_url=page_url,
                language=language,
            )
        logger.info(
            "[DocSummary] Extract stored source=%s diagram=%s package user=%s request_id=%s",
            kind,
            diagram_id,
            user_id,
            http_request_id or "none",
        )
    except _DOC_SUMMARY_WEB_PERSIST_ERRORS as exc:
        logger.warning(
            "[DocSummary] Extract store failed source=%s diagram=%s user=%s request_id=%s: %s",
            kind,
            diagram_id,
            user_id,
            http_request_id or "none",
            exc,
        )


def _sanitize_correlation_header(value: Optional[str], max_len: int = 128) -> Optional[str]:
    """Normalize X-Request-Id / client hints for logs and LLM metadata."""
    if not value or not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped:
        return None
    return stripped[:max_len]


@router.post("/generate_from_web_content")
async def generate_from_web_content(
    req: WebContentGenerateRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Generate a mind map specification from extracted web page text (mind map only).

    Rate limited: 100 requests per minute per user/IP.
    """
    if current_user is not None:
        await assert_student_ai_capability(db, current_user, request, "web_generate")
    return await _generate_mindmap_from_resolved_content(
        page_content=req.page_content.strip(),
        language=req.language,
        content_format=req.content_format,
        page_title=req.page_title,
        page_url=req.page_url,
        request=request,
        current_user=current_user,
        endpoint_path="/api/generate_from_web_content",
        rate_limit_key="generate_from_web_content",
        require_chrome_tier=True,
        diagram_type=req.diagram_type,
    )


@router.post("/canvas/generate_mindmap_from_document")
async def canvas_generate_mindmap_from_document(
    req: CanvasDocumentMindmapRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Canvas document summary panel — text paste, uploaded doc, or web URL."""
    await assert_student_ai_capability(db, current_user, request, "file_generate")
    page_content, page_title, page_url = await _resolve_canvas_page_content(req)
    return await _generate_mindmap_from_resolved_content(
        page_content=page_content,
        language=req.language,
        content_format=req.content_format,
        page_title=page_title,
        page_url=page_url,
        request=request,
        current_user=current_user,
        endpoint_path="/api/canvas/generate_mindmap_from_document",
        rate_limit_key="canvas_generate_mindmap_from_document",
        require_chrome_tier=False,
        diagram_type=req.diagram_type,
    )


@router.post("/canvas/generate_mindmap_from_document_file")
async def canvas_generate_mindmap_from_document_file(
    request: Request,
    file: UploadFile = File(...),
    language: str = Form("zh"),
    diagram_type: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Canvas document summary panel — extract PDF/DOCX text then generate the open diagram type."""
    await assert_student_ai_capability(db, current_user, request, "file_generate")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(raw) > _MAX_DOC_BYTES:
        raise HTTPException(status_code=413, detail="Document too large")

    suffix = Path(file.filename or "upload.pdf").suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Unsupported document type")

    temp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(raw)
            temp_path = Path(tmp.name)

        processor = DocumentProcessor()
        file_type = processor.get_file_type(str(temp_path))
        if file_type not in _ALLOWED_DOC_TYPES or not processor.is_supported(file_type):
            raise HTTPException(status_code=400, detail="Unsupported document type")

        extracted = processor.extract_text(str(temp_path), file_type)
        if not extracted or not extracted.strip():
            raise HTTPException(status_code=422, detail="No text extracted from document")

        page_title = (file.filename or "Document").strip()[:500]
        return await _generate_mindmap_from_resolved_content(
            page_content=extracted.strip()[:DOC_SUMMARY_MAX_INPUT_CHARS],
            language=language,
            content_format="text/plain",
            page_title=page_title,
            page_url=None,
            request=request,
            current_user=current_user,
            endpoint_path="/api/canvas/generate_mindmap_from_document_file",
            rate_limit_key="canvas_generate_mindmap_from_document_file",
            require_chrome_tier=False,
            source_kind="document",
            diagram_type=diagram_type,
        )
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)


@router.post("/canvas/generate_mindmap_from_image")
async def canvas_generate_mindmap_from_image(
    request: Request,
    file: UploadFile = File(...),
    language: str = Form("zh"),
    diagram_id: Optional[str] = Form(None),
    apply_to_library: bool = Form(False),
    generation_instructions: Optional[str] = Form(None),
    diagram_type: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Vision auto-detect hand-drawn mind maps; else OCR text then generate.

    When the image is a mind/concept map, ``qwen3.8-flash`` (``DASHSCOPE_VISION_MODEL``)
    rebuilds ``topic`` + ``children``. Otherwise falls back to OCR → text generation.
    Optional ``diagram_id`` + ``apply_to_library`` writes the rebuilt spec to the library
    and wakes desktop Kitty to reload.
    """
    await assert_student_ai_capability(db, current_user, request, "file_generate")
    mime = _image_content_type(file)
    if mime not in _ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported image type")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(raw) > _MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image too large")

    page_title = (file.filename or "Image").strip()[:500]
    vision = None
    try:
        vision = await detect_and_rebuild_mindmap_from_image(
            raw,
            mime_type=mime,
            language=language,
        )
    except VISION_MINDMAP_CALL_ERRORS as exc:
        logger.warning(
            "[VisionMindmap] detect failed user=%s: %s",
            current_user.id,
            exc,
        )

    if vision is not None and vision.is_mindmap and vision.spec is not None:
        identifier = get_rate_limit_identifier(current_user, request)
        await check_endpoint_rate_limit(
            "canvas_generate_mindmap_from_image",
            identifier,
            max_requests=100,
            window_seconds=60,
        )
        agent = MindMapAgent(model="qwen")
        is_valid, validation_msg = agent.validate_output(vision.spec)
        if not is_valid:
            logger.warning(
                "[VisionMindmap] rebuilt spec invalid user=%s: %s",
                current_user.id,
                validation_msg,
            )
        else:
            enhanced = await agent.enhance_spec(vision.spec)
            result: dict = {
                "success": True,
                "spec": enhanced,
                "diagram_type": agent.diagram_type,
                "is_mindmap": True,
                "confidence": vision.confidence,
                "reason": vision.reason,
                "source": "vision_structure",
            }
            if apply_to_library and diagram_id:
                org_id = getattr(current_user, "organization_id", None)
                apply_status = await apply_rebuilt_mindmap_to_library(
                    user_id=int(current_user.id),
                    diagram_id=str(diagram_id),
                    spec=enhanced,
                    language=language,
                    title=page_title,
                    organization_id=int(org_id) if org_id is not None else None,
                )
                result["library"] = apply_status
            if current_user.id:
                schedule_module_activity(
                    user=current_user,
                    module="canvas",
                    redis_activity_type="diagram_generation",
                    request=request,
                    details={"endpoint": "generate_mindmap_from_image", "diagram_type": "mind_map"},
                    detail=f"vision_mindmap {page_title or '-'}",
                    usage_source="mindgraph",
                    usage_action="diagram_generate",
                    title=page_title,
                    prompt_preview=page_title or "vision_mindmap",
                    diagram_type="mind_map",
                    diagram_id=str(diagram_id) if diagram_id else None,
                )
            return result

    suffix = Path(file.filename or "upload.jpg").suffix or ".jpg"
    temp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(raw)
            temp_path = Path(tmp.name)

        processor = DocumentProcessor()
        extracted = processor.extract_text(str(temp_path), mime or "image/jpeg")
        if not extracted or not extracted.strip():
            raise HTTPException(status_code=422, detail="No text extracted from image")

        generated = await _generate_mindmap_from_resolved_content(
            page_content=extracted.strip()[:DOC_SUMMARY_MAX_INPUT_CHARS],
            language=language,
            content_format="text/plain",
            page_title=page_title,
            page_url=None,
            request=request,
            current_user=current_user,
            endpoint_path="/api/canvas/generate_mindmap_from_image",
            rate_limit_key="canvas_generate_mindmap_from_image",
            require_chrome_tier=False,
            source_kind="document",
            generation_instructions=generation_instructions,
            diagram_type=diagram_type,
        )
        if isinstance(generated, dict):
            generated["is_mindmap"] = False
            generated["source"] = "ocr_generate"
            if vision is not None:
                generated["confidence"] = vision.confidence
                generated["reason"] = vision.reason
        return generated
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)


@router.post("/canvas/generate_mindmap_from_package")
async def canvas_generate_mindmap_from_package(
    req: GenerateMindmapFromPackageRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Generate mind map from a Document Summary package (extracted markdown or RAG)."""
    await assert_student_ai_capability(db, current_user, request, "file_generate")
    user_id = current_user.id
    query = (req.topic_hint or "").strip() or "key themes and structure"
    language = req.language

    path: Optional[str] = None
    lite_package_id: Optional[int] = None
    lite_candidates: list = []
    rag_scope = None

    try:
        async with actor_rls_session(current_user) as session:
            pkg_service = KnowledgePackageService(session, user_id)
            package = await pkg_service.resolve_package_for_mindmap_generate(
                package_id=int(req.package_id) if req.package_id else None,
                diagram_id=str(req.diagram_id) if req.diagram_id else None,
            )

            # Document Summary lite: collect extract metas only (COS/LLM outside session).
            if package is not None and package.source == "doc_summary":
                ingest_service = DocSummaryIngestService(session, user_id)
                lite_package_id = int(package.id)
                lite_candidates = await ingest_service.list_completed_extract_candidates(lite_package_id)
                path = "lite"
            elif package is None:
                raise HTTPException(
                    status_code=422,
                    detail="No Document Summary package found for this diagram",
                )
            elif not config.FEATURE_KNOWLEDGE_SPACE:
                raise HTTPException(status_code=403, detail="Knowledge Space is disabled")
            elif req.package_id:
                rag_scope = await resolve_package_rag_scope_by_id(session, user_id, int(req.package_id))
                path = "rag"
            else:
                rag_scope = await resolve_diagram_rag_scope(session, user_id, str(req.diagram_id))
                path = "rag"
    except ValueError as exc:
        logger.warning("[DocSummary] generate resolve denied user=%s: %s", user_id, exc)
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DATABASE_ERRORS as exc:
        logger.error("[DocSummary] generate resolve DB failed user=%s: %s", user_id, exc)
        raise HTTPException(
            status_code=503,
            detail="Database temporarily unavailable",
        ) from exc

    if path == "lite":
        assert lite_package_id is not None
        try:
            extract = await DocSummaryIngestService.read_candidates_markdown(
                lite_package_id,
                lite_candidates,
            )
        except DocSummaryStorageConflictError as exc:
            if exc.document_id is not None:
                try:
                    async with actor_rls_session(current_user) as session:
                        ingest_service = DocSummaryIngestService(session, user_id)
                        await ingest_service.reconcile_conflict_document(
                            exc.package_id,
                            exc.document_id,
                            exc.object_id,
                        )
                except (ValueError, *DATABASE_ERRORS) as reconcile_exc:
                    logger.error(
                        "[DocSummary] reconcile after COS miss failed user=%s: %s",
                        user_id,
                        reconcile_exc,
                    )
                    raise HTTPException(status_code=503, detail="Storage temporarily unavailable") from reconcile_exc
            raise HTTPException(
                status_code=409,
                detail=storage_conflict_detail(
                    package_id=exc.package_id,
                    object_id=exc.object_id,
                ),
            ) from exc
        except (*LLM_PIPELINE_ERRORS, *REDIS_ERRORS) as exc:
            logger.error("[DocSummary] generate COS/Redis failed user=%s: %s", user_id, exc)
            raise HTTPException(
                status_code=503,
                detail="Storage temporarily unavailable",
            ) from exc

        if not extract:
            raise HTTPException(status_code=422, detail="No extracted content in package yet")
        markdown, _ = extract
        if content_exceeds_model_input(len(markdown)):
            raise HTTPException(
                status_code=413,
                detail=content_too_long_detail(char_count=len(markdown)),
            )
        return await _generate_mindmap_from_resolved_content(
            page_content=markdown,
            language=language,
            content_format="text/markdown",
            page_title=req.topic_hint or "Document Summary",
            page_url=None,
            request=request,
            current_user=current_user,
            endpoint_path="/api/canvas/generate_mindmap_from_package",
            rate_limit_key="canvas_generate_mindmap_from_package",
            require_chrome_tier=False,
            source_kind="document",
            generation_instructions=req.generation_instructions,
            diagram_type=req.diagram_type,
            topic_hint=req.topic_hint,
        )

    try:
        pkg_result = await resolve_package_context_for_scope(
            user_id,
            rag_scope,
            query,
            language,
            stage="doc_summary_generate",
        )
    except DATABASE_ERRORS as exc:
        logger.error("[DocSummary] generate RAG context DB failed user=%s: %s", user_id, exc)
        raise HTTPException(
            status_code=503,
            detail="Database temporarily unavailable",
        ) from exc
    except LLM_PIPELINE_ERRORS as exc:
        logger.error("[DocSummary] generate RAG context failed user=%s: %s", user_id, exc)
        raise HTTPException(
            status_code=503,
            detail="Retrieval service temporarily unavailable",
        ) from exc

    if not pkg_result.package_active:
        raise HTTPException(status_code=422, detail="No indexed sources in package yet")
    if pkg_result.retrieval_failed:
        raise HTTPException(status_code=503, detail="Retrieval service temporarily unavailable")
    if not pkg_result.context_block.strip():
        raise HTTPException(status_code=422, detail="No retrievable content from package corpus")

    return await _generate_mindmap_from_resolved_content(
        page_content=pkg_result.context_block,
        language=language,
        content_format="text/plain",
        page_title=req.topic_hint or "Document Summary",
        page_url=None,
        request=request,
        current_user=current_user,
        endpoint_path="/api/canvas/generate_mindmap_from_package",
        rate_limit_key="canvas_generate_mindmap_from_package",
        require_chrome_tier=False,
        source_kind="document",
        generation_instructions=req.generation_instructions,
        diagram_type=req.diagram_type,
        topic_hint=req.topic_hint,
    )


@router.post("/web_content_mindmap_png")
async def web_content_mindmap_png(
    req: WebContentMindmapPngRequest,
    request: Request,
    x_language: Optional[str] = None,
    current_user: Optional[User] = Depends(get_current_user_or_api_key),
):
    """
    Generate mind map from web page text and return a PNG file (single round-trip).

    Rate limited: 100 requests per minute per user/IP (PNG generation is expensive).
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("web_content_mindmap_png", identifier, max_requests=100, window_seconds=60)

    accept_language = request.headers.get("Accept-Language", "")
    lang = get_request_language(x_language, accept_language)

    if current_user is not None:
        async with actor_rls_session(current_user) as db:
            await assert_user_has_school_tier_feature(
                db,
                current_user,
                TIER_FEATURE_CHROME_EXTENSION,
                lang,
            )

    user_id = current_user.id if current_user and hasattr(current_user, "id") else None
    organization_id = (
        getattr(current_user, "organization_id", None) if current_user and hasattr(current_user, "id") else None
    )

    http_request_id = _sanitize_correlation_header(request.headers.get("X-Request-Id"))
    client_label = client_source_from_request(request) or MG_CLIENT_UNSPECIFIED
    logger.info(
        "[TokenAudit] web_content_mindmap_png: user=%s, client=%s (%s), request_id=%s",
        user_id if user_id is not None else "anonymous",
        client_label,
        mg_client_display_label(client_label),
        http_request_id or "none",
    )

    if current_user and hasattr(current_user, "id"):
        await track_module_activity(
            user=current_user,
            module="canvas",
            redis_activity_type="diagram_generation",
            request=request,
            client_source=client_label,
            details={
                "diagram_type": "mind_map",
                "endpoint": "web_content_mindmap_png",
            },
            detail="web_content_mindmap_png",
            persist_usage=False,
        )

    page_content, prompt_kind, persist_kind = video_mindmap_binding(
        req.source_kind,
        req.page_title or "",
        req.page_content,
    )
    language = coerce_generation_language(req.language, page_content, req.page_title or "")
    agent = WebContentMindMapAgent(model="express")
    result = await agent.generate_from_page_content(
        page_content=page_content,
        language=language,
        content_format=req.content_format,
        page_title=req.page_title,
        page_url=req.page_url,
        user_id=user_id,
        organization_id=organization_id,
        request_type="diagram_generation",
        endpoint_path="/api/web_content_mindmap_png",
        http_request_id=http_request_id,
        source_kind=prompt_kind,
    )

    if not result.get("success"):
        detail = result.get("error") or "Generation failed"
        raise HTTPException(status_code=500, detail=detail)

    spec = result.get("spec")
    if not isinstance(spec, dict):
        raise HTTPException(status_code=500, detail=Messages.error("internal_error", lang))

    diagram_data = dict(spec)
    if isinstance(diagram_data, dict):
        if "is_learning_sheet" not in diagram_data:
            diagram_data["is_learning_sheet"] = False
        if "hidden_node_percentage" not in diagram_data:
            diagram_data["hidden_node_percentage"] = 0

    title = (req.page_title or "").strip()[:200] or "Web Content Mind Map"
    save_source = "chrome_extension" if client_label.endswith("-extension") else "mindgraph"

    screenshot_result, saved_diagram_id = await asyncio.gather(
        capture_diagram_screenshot(
            diagram_data=diagram_data,
            diagram_type="mind_map",
            width=req.width or 1200,
            height=req.height or 800,
        ),
        _try_save_to_library(
            user_id,
            title,
            diagram_data,
            language,
            http_request_id,
            organization_id,
            source_channel=save_source,
        ),
        return_exceptions=True,
    )

    if isinstance(screenshot_result, DiagramScreenshotError):
        raise screenshot_result
    if isinstance(screenshot_result, BaseException):
        exc = screenshot_result
        logger.error(
            "web_content_mindmap_png screenshot error: request_id=%s %s",
            http_request_id or "none",
            exc,
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail=Messages.error("export_failed", lang, str(exc))) from exc

    screenshot_bytes: bytes = screenshot_result
    save_error_type: Optional[str] = None
    if saved_diagram_id == _SAVE_LIMIT_REACHED:
        save_error_type = "limit_reached"
        saved_diagram_id = None
    elif not isinstance(saved_diagram_id, str):
        saved_diagram_id = None

    png_filename = "mindgraph-web-content.png"
    response_headers: dict = {"Content-Disposition": f'attachment; filename="{png_filename}"'}
    if saved_diagram_id:
        response_headers["X-MG-Diagram-Id"] = saved_diagram_id
        png_filename = f"mindgraph-{saved_diagram_id}.png"
        response_headers["Content-Disposition"] = f'attachment; filename="{png_filename}"'
    if save_error_type:
        response_headers["X-MG-Save-Error"] = save_error_type

    # Redis + [UserActivity] already recorded at request start; usage only on success
    if user_id:
        schedule_user_usage_activity(
            user_id=int(user_id),
            organization_id=organization_id,
            source="mindgraph",
            action="diagram_generate",
            title=title,
            prompt_preview=title,
            diagram_type="mind_map",
            diagram_id=saved_diagram_id,
        )

    # Same Document Summary session/COS binding as canvas: reopen diagram → extract.md.
    if user_id and isinstance(saved_diagram_id, str) and saved_diagram_id:
        await persist_doc_summary_web_extract_for_diagram(
            user_id=int(user_id),
            diagram_id=saved_diagram_id,
            page_content=page_content,
            page_title=req.page_title,
            page_url=req.page_url,
            language=language,
            http_request_id=http_request_id,
            source_kind=persist_kind,
        )

    return Response(
        content=screenshot_bytes,
        media_type="image/png",
        headers=response_headers,
    )
