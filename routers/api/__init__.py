"""
API Router Module
=================

Main API router that combines all sub-routers for the application.

This module imports and registers all API endpoint routers, including:
- Diagram generation and management
- File operations
- Frontend logging
- Knowledge Space operations
- And other feature-specific routers

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import importlib
import logging

from fastapi import APIRouter

from routers.features.showcase import admin as showcase_admin

from . import (
    activity,
    asr_realtime_ws,
    canvas_node_image,
    canvas_translate,
    client_bundles,
    config,
    desktop_pet_update,
    mindmate_seminar_unread,
    diagram_generation,
    diagram_optimize,
    diagram_node_ops,
    diagrams,
    diagram_folders,
    diagram_shares,
    diagram_share_links,
    library_conversation_clips,
    library_conversations,
    library_learning_sheets,
    library_teaching_designs,
    library_course_resources,
    diagram_share_ws,
    mindmate_folders,
    mindmate_org_members,
    dify_conversations,
    dify_files,
    extension_diagram_import,
    extension_pdf_text,
    extension_video_lesson,
    frontend_logging,
    image_generation,
    image_proxy,
    interactive_pages,
    teaching_skill_catalog,
    live_translate_ws,
    voice_notes_watch,
    voice_notes_ws,
    llm_operations,
    mindagent,
    mindmate_export,
    mindmate_export_dumps,
    mindmate_export_jobs,
    mindmap_export_fonts,
    novak_concept_map,
    png_export,
    school_host,
    worksheet_docx_export,
    teaching_design_docx_export,
    sse_streaming,
    web_content_generation,
    workshop_ws,
    training_routes,
    certification_routes,
    training_center_routes,
    training_remote_ws,
    slides_remote_routes,
    slides_remote_ws,
)

logger = logging.getLogger(__name__)

# Always import when possible; feature_flag_gate + per-route checks enforce FEATURE_*.
KNOWLEDGE_SPACE_MODULE = None
try:
    from . import knowledge_space as KNOWLEDGE_SPACE_MODULE
except (ImportError, ModuleNotFoundError, AttributeError, TypeError) as e:
    KNOWLEDGE_SPACE_MODULE = None
    logger.debug("[API] Failed to import knowledge_space router: %s", e, exc_info=True)

DOC_SUMMARY_MODULE = None
try:
    DOC_SUMMARY_MODULE = importlib.import_module("routers.api.doc_summary")
except (ImportError, ModuleNotFoundError, AttributeError, TypeError) as e:
    DOC_SUMMARY_MODULE = None
    logger.debug("[API] Failed to import doc_summary router: %s", e, exc_info=True)

MINDBOT_MODULE = None
try:
    from . import mindbot as MINDBOT_MODULE
except (ImportError, ModuleNotFoundError, AttributeError, TypeError) as e:
    MINDBOT_MODULE = None
    logger.debug("[API] Failed to import mindbot router: %s", e, exc_info=True)

mindmate_seminar_routes_module = None
mindmate_seminar_ws_module = None
mindmate_notify_ws_module = None
try:
    from . import mindmate_seminar_routes as mindmate_seminar_routes_module
    from . import mindmate_seminar_ws as mindmate_seminar_ws_module
    from . import mindmate_notify_ws as mindmate_notify_ws_module
except (ImportError, ModuleNotFoundError, AttributeError, TypeError) as e:
    mindmate_seminar_routes_module = None
    mindmate_seminar_ws_module = None
    mindmate_notify_ws_module = None
    logger.debug("[API] Failed to import mindmate collab routers: %s", e, exc_info=True)

# Create main router with prefix and tags
router = APIRouter(prefix="/api", tags=["api"])

# Include all sub-routers
router.include_router(config.router)
router.include_router(school_host.router)
router.include_router(activity.router)
router.include_router(client_bundles.router)
router.include_router(desktop_pet_update.router)
router.include_router(mindmate_seminar_unread.router)
router.include_router(diagram_generation.router)
router.include_router(canvas_translate.router)
router.include_router(canvas_node_image.router)
router.include_router(diagram_optimize.router)
router.include_router(novak_concept_map.router)
router.include_router(web_content_generation.router)
router.include_router(extension_diagram_import.router)
router.include_router(extension_pdf_text.router)
router.include_router(extension_video_lesson.router)
router.include_router(png_export.router)
router.include_router(image_generation.router)
router.include_router(mindagent.router)
router.include_router(interactive_pages.router, prefix="/teaching-workspace")
router.include_router(teaching_skill_catalog.router, prefix="/teaching-workspace")
router.include_router(worksheet_docx_export.router)
router.include_router(teaching_design_docx_export.router)
router.include_router(mindmap_export_fonts.router)
router.include_router(sse_streaming.router)
router.include_router(llm_operations.router)
router.include_router(frontend_logging.router)
router.include_router(dify_files.router)
router.include_router(dify_conversations.router)
router.include_router(image_proxy.router)
router.include_router(mindmate_export.router)
router.include_router(mindmate_export_dumps.router)
router.include_router(mindmate_export_jobs.router)
router.include_router(diagrams.router)
router.include_router(diagram_folders.router)
router.include_router(library_conversation_clips.router)
router.include_router(library_conversations.router)
router.include_router(library_learning_sheets.router)
router.include_router(library_teaching_designs.router)
router.include_router(library_course_resources.router)
router.include_router(diagram_shares.router)
router.include_router(diagram_share_links.router)
router.include_router(diagram_share_ws.router)
router.include_router(mindmate_folders.router)
router.include_router(mindmate_org_members.router)
router.include_router(diagram_node_ops.router)
router.include_router(workshop_ws.router)
router.include_router(training_routes.router)
router.include_router(certification_routes.router)
router.include_router(training_center_routes.router, prefix="/certification/courses")
router.include_router(showcase_admin.router)
router.include_router(training_remote_ws.router)
router.include_router(slides_remote_routes.router)
router.include_router(slides_remote_ws.router)
if mindmate_seminar_routes_module is not None:
    router.include_router(mindmate_seminar_routes_module.router)
if mindmate_seminar_ws_module is not None:
    router.include_router(mindmate_seminar_ws_module.router)
if mindmate_notify_ws_module is not None:
    router.include_router(mindmate_notify_ws_module.router)
router.include_router(asr_realtime_ws.router)
router.include_router(live_translate_ws.router)
router.include_router(voice_notes_ws.router)
router.include_router(voice_notes_watch.router)

# Knowledge Space router (has its own prefix)
if KNOWLEDGE_SPACE_MODULE is not None:
    router.include_router(KNOWLEDGE_SPACE_MODULE.router)
    logger.debug("[API] Knowledge Space router registered at /api/knowledge-space")
else:
    logger.warning(
        "[API] Knowledge Space router NOT registered - import failed or router is None. "
        "Check DEBUG logs for details. This may be due to a missing dependency (Celery)."
    )

# Document Summary — short /api/doc-summary/* paths (split from knowledge-space URLs)
if DOC_SUMMARY_MODULE is not None:
    router.include_router(DOC_SUMMARY_MODULE.router)
    logger.debug("[API] Document Summary router registered at /api/doc-summary")
else:
    logger.warning("[API] Document Summary router NOT registered - import failed or router is None.")

if MINDBOT_MODULE is not None:
    router.include_router(MINDBOT_MODULE.router)
    logger.debug("[API] MindBot router registered at /api/mindbot")
else:
    logger.warning("[API] MindBot router NOT registered - import failed or router is None.")

if mindmate_seminar_routes_module is None:
    logger.warning("[API] MindMate collab routers NOT registered - import failed or router is None.")

__all__ = ["router"]
