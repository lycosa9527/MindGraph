"""Diagram Storage API Router.

API endpoints for user diagram storage:
- POST /api/diagrams - Create new diagram
- GET /api/diagrams - List user's diagrams (paginated)
- GET /api/diagrams/{id} - Get specific diagram
- PUT /api/diagrams/{id} - Update diagram
- DELETE /api/diagrams/{id} - Soft delete diagram
- POST /api/diagrams/{id}/duplicate - Duplicate diagram
- POST /api/diagrams/{id}/pin - Pin/unpin diagram to top

Rate limited: 100 requests per minute per user.
Max diagrams per user: tier-based (trial schools: 20; paid tiers and personal accounts: unlimited).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import io
import json
import logging
from datetime import UTC, datetime
from typing import Any, Optional

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import Response
from PIL import Image
from qrcode import constants as qrcode_constants
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.domain.diagram_snapshots import DiagramSnapshot
from models.domain.diagrams import Diagram
from models.domain.messages import Language
from models.requests.requests_diagram import (
    DiagramCreateRequest,
    DiagramKnowledgePackageRequest,
    DiagramMoveFolderRequest,
    DiagramUpdateRequest,
    SnapshotRenameRequest,
    SnapshotTakeRequest,
)
from models.responses import (
    DiagramListItem,
    DiagramListResponse,
    DiagramResponse,
    SnapshotListResponse,
    SnapshotMetadata,
    SnapshotRecallResponse,
)
from routers.api.diagrams_workshop_routes import router as workshop_router
from routers.api.diagrams_workshop_save import save_spec_outside_workshop
from routers.auth.dependencies import get_language_dependency
from services.online_collab.core.online_collab_manager import (
    get_online_collab_manager,
)
from services.online_collab.lifecycle.online_collab_expiry import is_online_collab_expired
from services.online_collab.spec.online_collab_live_spec import (
    read_live_spec,
    spec_for_snapshot,
)
from services.diagram.semantic_spec_validation import ensure_valid_semantic_spec
from services.diagram.spec_coerce import coerce_diagram_spec
from services.diagram.source_channel import (
    parse_list_source_channel,
    resolve_diagram_source_channel,
)
from services.redis.cache._redis_diagram_cache_helpers import MAX_SPEC_SIZE_KB
from services.redis.cache.diagram_save_errors import STALE_ACCOUNT_SAVE_ERROR
from services.learning_space.assignments import assert_homework_diagram_writable
from services.diagram_shares.access import (
    grantee_user_ids,
    library_access,
    set_share_folder,
    set_share_pinned,
    spec_write_owner_id,
)
from services.diagram_shares.lease import clear_lease
from services.knowledge.knowledge_package_service import KnowledgePackageService
from services.redis.cache.redis_diagram_cache import DiagramLibraryUnavailable, get_diagram_cache
from services.auth.thinking_coin.client_event_service import load_user_org
from services.auth.thinking_coin.event_hub import mutation_to_footer, track_client_event
from services.monitoring.module_activity import schedule_module_activity
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, DATABASE_ERRORS, REDIS_ERRORS
from utils.auth import get_current_user
from utils.auth.school_tier import (
    diagram_limit_reached_message,
    max_diagrams_for_authenticated_user,
    max_diagrams_for_user,
    parse_diagram_save_limit_error,
)
from utils.auth.thinking_coin_config import EVENT_DIAGRAM_SAVE, EVENT_DIAGRAM_SNAPSHOT
from utils.db.session_open import actor_rls_session, user_rls_session

from .helpers import (
    check_endpoint_rate_limit,
    get_rate_limit_identifier,
    log_diagram_edit,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["diagrams"])
router.include_router(workshop_router)


def _diagram_limit_http_detail(error: str | None, lang: Language) -> str | None:
    """Diagram limit http detail."""
    cap = parse_diagram_save_limit_error(error)
    if cap is None:
        return None
    return diagram_limit_reached_message(lang, cap)


def _knowledge_package_id(diagram: dict) -> Optional[int]:
    raw = diagram.get("knowledge_package_id")
    if isinstance(raw, int):
        return raw
    return None


def _as_utc_aware_datetime(value: datetime | str) -> datetime:
    """Normalize ISO strings / naive datetimes to UTC-aware for CAS compare."""
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        parsed = value
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _updated_at_matches(expected: datetime, stored: datetime | str | None) -> bool:
    """Return True when expected matches stored updated_at (Z / +00:00 tolerant)."""
    if stored is None:
        return False
    return _as_utc_aware_datetime(expected) == _as_utc_aware_datetime(stored)


def _list_updated_at(value: object) -> datetime:
    """Parse a list-row timestamp, falling back when the stored value is unusable."""
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if isinstance(value, str) and value:
        try:
            return _as_utc_aware_datetime(value)
        except (ValueError, TypeError):
            return datetime.now(UTC)
    return datetime.now(UTC)


async def _library_access_or_unavailable(user_id: int, diagram_id: str):
    """Resolve library access, or 503 when the lookup itself failed."""
    access = await library_access(user_id, diagram_id)
    if access.uncertain:
        raise HTTPException(status_code=503, detail="Diagram access unavailable")
    return access


async def _get_diagram_as_org_workshop_participant(
    diagram_id: str,
    requesting_org_id: Optional[int],
    viewer_user_id: int,
) -> Optional[dict]:
    """
    Return raw diagram data dict for a participant accessing via an active org
    workshop session.  Returns ``None`` if no matching active org session exists
    or the requester's org does not match the diagram owner's org.

    This supplements ``cache.get_diagram(user_id, diagram_id)`` which only
    returns diagrams owned by the requesting user.  Org participants need read
    access to diagrams they don't own so their CanvasPage can bootstrap before
    the WS snapshot arrives.
    """
    if not requesting_org_id:
        return None
    try:
        async with user_rls_session(viewer_user_id, requesting_org_id) as db:
            result = await db.execute(
                select(Diagram, User)
                .join(User, User.id == Diagram.user_id)
                .where(
                    Diagram.id == diagram_id,
                    ~Diagram.is_deleted,
                    Diagram.workshop_code.isnot(None),
                    or_(
                        Diagram.workshop_expires_at.is_(None),
                        Diagram.workshop_expires_at > datetime.now(UTC),
                    ),
                    or_(
                        Diagram.workshop_visibility.is_(None),
                        Diagram.workshop_visibility == "organization",
                    ),
                    User.organization_id == requesting_org_id,
                )
            )
            row = result.first()
            if row is None:
                return None
            d, _ = row
            if is_online_collab_expired(d.workshop_expires_at):
                return None
            spec: dict = coerce_diagram_spec(getattr(d, "spec", None))
            created_at_val = getattr(d, "created_at", None)
            updated_at_val = getattr(d, "updated_at", None)
            return {
                "id": d.id,
                "user_id": d.user_id,
                "title": d.title,
                "diagram_type": d.diagram_type,
                "spec": spec,
                "language": getattr(d, "language", "zh"),
                "thumbnail": getattr(d, "thumbnail", None),
                "created_at": created_at_val.isoformat() if created_at_val else None,
                "updated_at": updated_at_val.isoformat() if updated_at_val else None,
                "is_deleted": False,
            }
    except SQLAlchemyError as exc:
        logger.warning(
            "[Diagrams] org-participant fallback query failed diagram_id=%s: %s",
            diagram_id,
            exc,
        )
        return None


async def _diagram_spec_with_live_collab_overlay(
    diagram_id: str,
    spec: dict,
) -> dict:
    """When a workshop is active, prefer authoritative Redis live_spec for responses."""
    active_code = await get_online_collab_manager().get_active_online_collab_code_for_diagram(
        diagram_id,
    )
    if not active_code:
        return spec

    redis_client = get_async_redis()
    if not redis_client:
        return spec
    try:
        live_doc = await read_live_spec(redis_client, active_code)
        if live_doc:
            return spec_for_snapshot(live_doc)
    except REDIS_ERRORS as exc:
        logger.warning(
            "[Diagrams] live spec overlay failed diagram_id=%s: %s",
            diagram_id,
            exc,
        )
    return spec


@router.post("/diagrams", response_model=DiagramResponse)
async def create_diagram(
    req: DiagramCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    lang: Language = Depends(get_language_dependency),
):
    """
    Create a new diagram.

    Rate limited: 100 requests per minute per user.
    Max diagrams per user: tier-based (trial: 20; paid/personal: unlimited).
    """
    try:
        stored_channel = resolve_diagram_source_channel(req.source_channel)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid source_channel") from exc

    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    ensure_valid_semantic_spec(req.diagram_type, req.spec)

    cache = get_diagram_cache()
    try:
        async with actor_rls_session(current_user) as tier_db:
            diagram_cap = await max_diagrams_for_user(tier_db, current_user)
    except DATABASE_ERRORS as exc:
        logger.exception("[Diagrams] diagram cap lookup failed: %s", exc)
        raise HTTPException(status_code=503, detail="Diagram service unavailable") from exc

    user_org_id = getattr(current_user, "organization_id", None)
    success, diagram_id, error = await cache.save_diagram(
        user_id=current_user.id,
        diagram_id=None,  # New diagram
        title=req.title,
        diagram_type=req.diagram_type,
        spec=req.spec,
        language=req.language,
        thumbnail=req.thumbnail,
        max_per_user=diagram_cap,
        organization_id=user_org_id,
        source_channel=stored_channel,
    )

    if not success:
        if error == STALE_ACCOUNT_SAVE_ERROR:
            raise HTTPException(status_code=401, detail=error)
        limit_detail = _diagram_limit_http_detail(error, lang)
        if limit_detail is not None:
            raise HTTPException(status_code=403, detail=limit_detail)
        raise HTTPException(status_code=400, detail=error or "Failed to create diagram")

    # Get the created diagram
    if not diagram_id:
        raise HTTPException(status_code=500, detail="Diagram created but ID is missing")
    diagram = await cache.get_diagram(current_user.id, diagram_id)
    if not diagram:
        raise HTTPException(status_code=500, detail="Diagram created but failed to retrieve")

    save_title = diagram.get("title") or req.title
    save_dtype = diagram.get("diagram_type") or req.diagram_type
    schedule_module_activity(
        user=current_user,
        module="canvas",
        redis_activity_type="diagram_save",
        request=request,
        details={"diagram_type": save_dtype, "diagram_id": diagram_id},
        detail=f"{save_dtype} title={save_title or ''}",
        usage_source="mindgraph",
        usage_action="diagram_save",
        title=save_title,
        diagram_type=save_dtype,
        diagram_id=diagram_id,
    )

    coins_footer: dict[str, Any] = {}
    try:
        async with actor_rls_session(current_user) as db:
            org = await load_user_org(current_user)
            save_mutation = await track_client_event(db, current_user, org, EVENT_DIAGRAM_SAVE)
            coins_footer = mutation_to_footer(save_mutation)
    except DATABASE_ERRORS as exc:
        logger.warning("[Diagrams] thinking-coin footer failed diagram_id=%s: %s", diagram_id, exc)

    created_raw = diagram.get("created_at")
    updated_raw = diagram.get("updated_at")
    try:
        created_at = (
            _as_utc_aware_datetime(created_raw) if isinstance(created_raw, (datetime, str)) else datetime.now(UTC)
        )
        updated_at = (
            _as_utc_aware_datetime(updated_raw) if isinstance(updated_raw, (datetime, str)) else datetime.now(UTC)
        )
    except (TypeError, ValueError):
        created_at = datetime.now(UTC)
        updated_at = datetime.now(UTC)

    response = DiagramResponse(
        id=str(diagram["id"]),
        title=diagram["title"],
        diagram_type=diagram["diagram_type"],
        spec=diagram["spec"] if isinstance(diagram.get("spec"), dict) else {},
        language=diagram.get("language", "zh"),
        thumbnail=diagram.get("thumbnail"),
        knowledge_package_id=_knowledge_package_id(diagram),
        created_at=created_at,
        updated_at=updated_at,
        library_saved_at=_list_updated_at(diagram.get("library_saved_at")) if diagram.get("library_saved_at") else None,
    )
    if coins_footer.get("eligible"):
        return {**response.model_dump(), "thinking_coins": coins_footer}
    return response


@router.get("/diagrams", response_model=DiagramListResponse)
async def list_diagrams(
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=50, description="Items per page"),
    source_channel: Optional[str] = Query(
        None,
        max_length=32,
        description="Optional provenance filter (mindgraph or voice_notes)",
    ),
    current_user: User = Depends(get_current_user),
):
    """
    List user's diagrams with pagination.

    Rate limited: 100 requests per minute per user.
    """
    try:
        channel = parse_list_source_channel(source_channel)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid source_channel") from exc

    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    cache = get_diagram_cache()
    diagram_cap = await max_diagrams_for_authenticated_user(current_user)
    try:
        result = await cache.list_diagrams(
            current_user.id,
            page,
            page_size,
            max_per_user=diagram_cap,
            source_channel=channel,
        )
    except DiagramLibraryUnavailable as exc:
        raise HTTPException(status_code=503, detail="Diagram library unavailable") from exc

    # Convert to response models
    items = []
    for d in result["diagrams"]:
        ws_code = d.get("workshop_code")
        ws_expires_raw = d.get("workshop_expires_at")
        ws_expires = None
        if ws_expires_raw:
            try:
                ws_expires = datetime.fromisoformat(ws_expires_raw)
            except (ValueError, TypeError):
                ws_expires = None
        workshop_active = bool(ws_code) and not (ws_expires and is_online_collab_expired(ws_expires))
        items.append(
            DiagramListItem(
                id=d["id"],
                title=d["title"],
                diagram_type=d["diagram_type"],
                thumbnail=d.get("thumbnail"),
                updated_at=_list_updated_at(d.get("updated_at")),
                is_pinned=d.get("is_pinned", False),
                workshop_active=workshop_active,
                folder_id=d.get("folder_id"),
                library_saved_at=_list_updated_at(d.get("library_saved_at")) if d.get("library_saved_at") else None,
                is_learning_sheet=bool(d.get("is_learning_sheet")),
                source_channel=d.get("source_channel"),
                shared=bool(d.get("shared")),
                share_role=str(d.get("share_role") or "owner"),
            )
        )

    return DiagramListResponse(
        diagrams=items,
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"],
        has_more=result["has_more"],
        max_diagrams=result["max_diagrams"],
    )


@router.get("/diagrams/{diagram_id}", response_model=DiagramResponse)
async def get_diagram(
    diagram_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """
    Get a specific diagram by ID.

    Rate limited: 100 requests per minute per user.
    During an active collab session the live Redis spec is returned so the
    caller always sees the current collaborative state.
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    cache = get_diagram_cache()
    diagram = await cache.get_diagram(current_user.id, diagram_id)

    if not diagram:
        access = await _library_access_or_unavailable(int(current_user.id), diagram_id)
        if access.role == "recipient" and access.owner_user_id is not None:
            diagram = await cache.get_diagram(access.owner_user_id, diagram_id)

    if not diagram:
        # Ownership check failed.  Allow read access when the diagram is locked
        # inside an active org workshop and the requester belongs to the same org
        # as the diagram owner.  This covers participants who navigate to the
        # canvas URL directly (e.g. after a page reload) before the WebSocket
        # snapshot arrives.
        org_id = getattr(current_user, "organization_id", None)
        if org_id is not None:
            diagram = await _get_diagram_as_org_workshop_participant(
                diagram_id,
                org_id,
                int(current_user.id),
            )

    if not diagram:
        raise HTTPException(status_code=404, detail="Diagram not found")

    spec = diagram["spec"]
    spec = await _diagram_spec_with_live_collab_overlay(diagram_id, spec)

    return DiagramResponse(
        id=diagram["id"],
        title=diagram["title"],
        diagram_type=diagram["diagram_type"],
        spec=spec,
        language=diagram.get("language", "zh"),
        thumbnail=diagram.get("thumbnail"),
        knowledge_package_id=_knowledge_package_id(diagram),
        created_at=datetime.fromisoformat(diagram["created_at"]) if diagram.get("created_at") else datetime.now(UTC),
        updated_at=datetime.fromisoformat(diagram["updated_at"]) if diagram.get("updated_at") else datetime.now(UTC),
        library_saved_at=_list_updated_at(diagram.get("library_saved_at")) if diagram.get("library_saved_at") else None,
    )


@router.put("/diagrams/{diagram_id}/knowledge-package")
async def update_diagram_knowledge_package(
    diagram_id: str,
    req: DiagramKnowledgePackageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Set or clear the personal-knowledge folder used by this diagram."""
    service = KnowledgePackageService(db, current_user.id)
    outcome = await service.set_diagram_knowledge_package(diagram_id, req.package_id)
    if outcome == "missing":
        raise HTTPException(status_code=404, detail="Diagram not found")
    if outcome == "refused":
        raise HTTPException(status_code=400, detail="Folder has no completed file")
    await get_diagram_cache().invalidate_diagram(current_user.id, diagram_id)
    return {"package_id": req.package_id}


@router.put("/diagrams/{diagram_id}", response_model=DiagramResponse)
async def update_diagram(
    diagram_id: str,
    req: DiagramUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Update an existing diagram.

    Rate limited: 100 requests per minute per user.
    Spec updates are blocked until the workshop's final save has committed.
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    cache = get_diagram_cache()
    share_tab = (request.headers.get("x-mg-share-tab") or "").strip() or None
    storage_user_id, write_error = await spec_write_owner_id(
        int(current_user.id),
        diagram_id,
        share_tab,
    )
    if write_error == "viewer":
        raise HTTPException(status_code=403, detail="Someone else is editing this diagram")
    if write_error == "unavailable":
        raise HTTPException(status_code=503, detail="Diagram access unavailable")
    if storage_user_id is None:
        raise HTTPException(status_code=404, detail="Diagram not found")

    existing = await cache.get_diagram(storage_user_id, diagram_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Diagram not found")

    await assert_homework_diagram_writable(db, storage_user_id, diagram_id)

    if req.if_updated_at is not None and not _updated_at_matches(
        req.if_updated_at,
        existing.get("updated_at"),
    ):
        raise HTTPException(
            status_code=409,
            detail="Diagram was modified elsewhere; reload and retry.",
        )

    title = req.title if req.title is not None else existing["title"]
    thumbnail = req.thumbnail if req.thumbnail is not None else existing.get("thumbnail")

    if req.spec is None:
        # Title/thumbnail-only: never rewrite spec from a possibly stale cache blob.
        success, error = await cache.update_diagram_meta_only(
            user_id=storage_user_id,
            diagram_id=diagram_id,
            title=title,
            thumbnail=thumbnail,
        )
        if not success:
            raise HTTPException(status_code=400, detail=error or "Failed to update diagram")
        diagram = await cache.get_diagram(storage_user_id, diagram_id)
        if not diagram:
            raise HTTPException(status_code=500, detail="Diagram updated but failed to retrieve")
    else:
        diagram = await save_spec_outside_workshop(
            owner_id=storage_user_id,
            diagram_id=diagram_id,
            organization_id=getattr(current_user, "organization_id", None),
            existing=existing,
            expected_updated_at=_as_utc_aware_datetime(existing["updated_at"]),
            title=title,
            spec=req.spec,
            thumbnail=thumbnail,
        )

    for grantee_id in await grantee_user_ids(storage_user_id, diagram_id):
        await cache.invalidate_user_list(grantee_id)

    logger.info("[Diagrams] Updated diagram %s for user %s", diagram_id, current_user.id)

    edit_count = getattr(req, "edit_count", None)
    await log_diagram_edit(current_user, db, count=edit_count if edit_count else 1)

    overlay_spec = await _diagram_spec_with_live_collab_overlay(
        diagram_id,
        diagram["spec"],
    )

    return DiagramResponse(
        id=diagram["id"],
        title=diagram["title"],
        diagram_type=diagram["diagram_type"],
        spec=overlay_spec,
        language=diagram.get("language", "zh"),
        thumbnail=diagram.get("thumbnail"),
        knowledge_package_id=_knowledge_package_id(diagram),
        created_at=datetime.fromisoformat(diagram["created_at"]) if diagram.get("created_at") else datetime.now(UTC),
        updated_at=datetime.fromisoformat(diagram["updated_at"]) if diagram.get("updated_at") else datetime.now(UTC),
        library_saved_at=_list_updated_at(diagram.get("library_saved_at")) if diagram.get("library_saved_at") else None,
    )


@router.delete("/diagrams/{diagram_id}")
async def delete_diagram(
    diagram_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """
    Soft delete a diagram.

    Rate limited: 100 requests per minute per user.
    Deletion is blocked while a live collab session is active; the caller must
    stop the workshop first to avoid orphaning Redis state and confusing peers.
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    active_code = await get_online_collab_manager().get_active_online_collab_code_for_diagram(diagram_id)
    if active_code:
        raise HTTPException(
            status_code=409,
            detail=("Diagram is in a live collaboration session — stop the workshop before deleting."),
        )

    cache = get_diagram_cache()
    access = await _library_access_or_unavailable(int(current_user.id), diagram_id)
    grantees: list[int] = []
    if access.role == "owner" and access.owner_user_id is not None:
        grantees = await grantee_user_ids(access.owner_user_id, diagram_id)
    success, error = await cache.delete_diagram(current_user.id, diagram_id)

    if not success:
        if "not found" in (error or "").lower():
            raise HTTPException(status_code=404, detail=error)
        raise HTTPException(status_code=400, detail=error or "Failed to delete diagram")

    await clear_lease(diagram_id)
    for grantee_id in grantees:
        await cache.invalidate_user_list(grantee_id)

    logger.info("[Diagrams] Deleted diagram %s for user %s", diagram_id, current_user.id)

    return {"success": True, "message": "Diagram deleted"}


@router.post("/diagrams/{diagram_id}/duplicate", response_model=DiagramResponse)
async def duplicate_diagram(
    diagram_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    lang: Language = Depends(get_language_dependency),
):
    """
    Duplicate an existing diagram.

    Rate limited: 100 requests per minute per user.
    Max diagrams per user: tier-based (trial: 20; paid/personal: unlimited).
    """
    # Rate limiting
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    cache = get_diagram_cache()
    async with actor_rls_session(current_user) as tier_db:
        diagram_cap = await max_diagrams_for_user(tier_db, current_user)
    success, new_id, error = await cache.duplicate_diagram(
        current_user.id,
        diagram_id,
        max_per_user=diagram_cap,
        organization_id=getattr(current_user, "organization_id", None),
        language=lang,
    )

    if not success:
        limit_detail = _diagram_limit_http_detail(error, lang)
        if limit_detail is not None:
            raise HTTPException(status_code=403, detail=limit_detail)
        if "not found" in (error or "").lower():
            raise HTTPException(status_code=404, detail=error)
        raise HTTPException(status_code=400, detail=error or "Failed to duplicate diagram")

    # Get the new diagram
    if not new_id:
        raise HTTPException(status_code=500, detail="Diagram duplicated but ID is missing")
    diagram = await cache.get_diagram(current_user.id, new_id)
    if not diagram:
        raise HTTPException(status_code=500, detail="Diagram duplicated but failed to retrieve")

    logger.info(
        "[Diagrams] Duplicated diagram %s to %s for user %s",
        diagram_id,
        new_id,
        current_user.id,
    )

    return DiagramResponse(
        id=diagram["id"],
        title=diagram["title"],
        diagram_type=diagram["diagram_type"],
        spec=diagram["spec"],
        language=diagram.get("language", "zh"),
        thumbnail=diagram.get("thumbnail"),
        knowledge_package_id=_knowledge_package_id(diagram),
        created_at=datetime.fromisoformat(diagram["created_at"]) if diagram.get("created_at") else datetime.now(UTC),
        updated_at=datetime.fromisoformat(diagram["updated_at"]) if diagram.get("updated_at") else datetime.now(UTC),
        library_saved_at=_list_updated_at(diagram.get("library_saved_at")) if diagram.get("library_saved_at") else None,
    )


@router.post("/diagrams/{diagram_id}/pin")
async def pin_diagram(
    diagram_id: str,
    request: Request,
    pinned: bool = Query(True, description="True to pin, False to unpin"),
    current_user: User = Depends(get_current_user),
):
    """
    Pin or unpin a diagram to appear at the top of the list.

    Rate limited: 100 requests per minute per user.
    """
    # Rate limiting
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    access = await _library_access_or_unavailable(int(current_user.id), diagram_id)
    if access.role == "recipient":
        if not await set_share_pinned(int(current_user.id), diagram_id, pinned):
            raise HTTPException(status_code=404, detail="Diagram not found")
        await get_diagram_cache().invalidate_user_list(int(current_user.id))
        action = "Pinned" if pinned else "Unpinned"
        logger.info("[Diagrams] %s diagram %s for user %s", action, diagram_id, current_user.id)
        return {
            "success": True,
            "message": f"Diagram {action.lower()}",
            "is_pinned": pinned,
        }

    cache = get_diagram_cache()
    success, error = await cache.pin_diagram(current_user.id, diagram_id, pinned)

    if not success:
        if "not found" in (error or "").lower():
            raise HTTPException(status_code=404, detail=error)
        raise HTTPException(status_code=400, detail=error or "Failed to pin diagram")

    action = "Pinned" if pinned else "Unpinned"
    logger.info("[Diagrams] %s diagram %s for user %s", action, diagram_id, current_user.id)

    return {
        "success": True,
        "message": f"Diagram {action.lower()}",
        "is_pinned": pinned,
    }


@router.post("/diagrams/{diagram_id}/library")
async def save_diagram_to_library(
    diagram_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Add a saved diagram to My library. Recent records keep the row either way."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    access = await _library_access_or_unavailable(int(current_user.id), diagram_id)
    if access.role == "recipient":
        return {"success": True, "library_saved_at": datetime.now(UTC).isoformat()}

    cache = get_diagram_cache()
    saved_at, error = await cache.save_diagram_to_library(current_user.id, diagram_id)
    if saved_at is None:
        if "not found" in (error or "").lower():
            raise HTTPException(status_code=404, detail=error)
        raise HTTPException(status_code=400, detail=error or "Failed to save diagram to library")

    logger.info("[Diagrams] Saved diagram %s to library for user %s", diagram_id, current_user.id)
    return {"success": True, "library_saved_at": saved_at}


@router.delete("/diagrams/{diagram_id}/library")
async def remove_diagram_from_library(
    diagram_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Drop My library membership. Recent records keep the saved diagram."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    access = await _library_access_or_unavailable(int(current_user.id), diagram_id)
    if access.role == "recipient":
        raise HTTPException(status_code=403, detail="Shared diagrams stay until the share is removed")

    cache = get_diagram_cache()
    ok, error = await cache.remove_diagram_from_library(current_user.id, diagram_id)
    if not ok:
        if "not found" in (error or "").lower():
            raise HTTPException(status_code=404, detail=error)
        raise HTTPException(status_code=400, detail=error or "Failed to remove diagram from library")

    logger.info("[Diagrams] Removed diagram %s from library for user %s", diagram_id, current_user.id)
    return {"success": True}


@router.post("/diagrams/{diagram_id}/folder")
async def move_diagram_to_folder(
    diagram_id: str,
    req: DiagramMoveFolderRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """
    Move a diagram into an archive folder, or back to uncategorized (folder_id=null).
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagrams", identifier, max_requests=100, window_seconds=60)

    access = await _library_access_or_unavailable(int(current_user.id), diagram_id)
    if access.role == "recipient":
        moved, move_error = await set_share_folder(int(current_user.id), diagram_id, req.folder_id)
        if not moved:
            if move_error == "folder":
                raise HTTPException(status_code=400, detail="Folder not found")
            raise HTTPException(status_code=404, detail="Diagram not found")
        await get_diagram_cache().invalidate_user_list(int(current_user.id))
        logger.info(
            "[Diagrams] Moved diagram %s to folder %s for user %s",
            diagram_id,
            req.folder_id,
            current_user.id,
        )
        return {"success": True, "folder_id": req.folder_id}

    cache = get_diagram_cache()
    success, error = await cache.move_diagram_to_folder(
        current_user.id,
        diagram_id,
        req.folder_id,
        organization_id=getattr(current_user, "organization_id", None),
    )
    if not success:
        if "not found" in (error or "").lower():
            raise HTTPException(status_code=404, detail=error)
        raise HTTPException(status_code=400, detail=error or "Failed to move diagram")

    logger.info(
        "[Diagrams] Moved diagram %s to folder %s for user %s",
        diagram_id,
        req.folder_id,
        current_user.id,
    )
    return {"success": True, "folder_id": req.folder_id}


@router.get("/qrcode")
async def generate_qrcode(
    data: str = Query(..., description="Data to encode in QR code"),
    size: int = Query(150, ge=50, le=500, description="QR code size in pixels"),
):
    """
    Generate a QR code image from text data.

    Returns PNG image of the QR code.
    No authentication required - QR codes are public data.
    """
    try:
        # Create QR code instance
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode_constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(data)
        qr.make(fit=True)

        # Create image
        qr_img = qr.make_image(fill_color="black", back_color="white")

        # Convert to bytes first, then reload as PIL Image for proper type handling
        temp_bytes = io.BytesIO()
        qr_img.save(temp_bytes, "PNG")
        temp_bytes.seek(0)
        img = Image.open(temp_bytes)

        # Resize to requested size
        if size != 150:  # Default size is 150x150
            img = img.resize((size, size), resample=Image.Resampling.LANCZOS)

        # Convert to bytes
        img_bytes = io.BytesIO()
        img.save(img_bytes, "PNG")
        img_bytes.seek(0)

        return Response(
            content=img_bytes.getvalue(),
            media_type="image/png",
            headers={
                "Cache-Control": "public, max-age=3600",  # Cache for 1 hour
            },
        )
    except BACKGROUND_INFRA_ERRORS as e:
        logger.error("[Diagrams] Error generating QR code: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to generate QR code") from e


# ============================================================================
# DIAGRAM SNAPSHOT ENDPOINTS
# ============================================================================

_SNAPSHOT_MAX = 10


async def _diagram_visible_in_cache(user_id: int, diagram_id: str) -> bool:
    """Return True if GET /diagrams/{id} would succeed (Redis diagram cache)."""
    cache = get_diagram_cache()
    cached = await cache.get_diagram(user_id, diagram_id)
    return cached is not None


def _snapshot_metadata(snapshot: DiagramSnapshot) -> SnapshotMetadata:
    """Build list/detail metadata for a snapshot row."""
    title = snapshot.title.strip() if isinstance(snapshot.title, str) else None
    return SnapshotMetadata(
        id=snapshot.id,
        version_number=snapshot.version_number,
        created_at=snapshot.created_at,
        title=title or None,
    )


@router.post("/diagrams/{diagram_id}/snapshots", response_model=SnapshotMetadata)
async def take_snapshot(
    diagram_id: str,
    req: SnapshotTakeRequest,
    request: Request,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """
    Take a snapshot of the current diagram spec.

    Stores an immutable copy of the diagram content (without LLM results).
    Max 10 snapshots per diagram; the oldest is removed and the remaining
    versions are renumbered when the limit is reached.
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagram_snapshots", identifier, max_requests=60, window_seconds=60)

    if not await _diagram_visible_in_cache(current_user.id, diagram_id):
        raise HTTPException(status_code=404, detail="Diagram not found")

    result = await db.execute(
        select(Diagram).where(Diagram.id == diagram_id, Diagram.user_id == current_user.id, ~Diagram.is_deleted)
    )
    diagram = result.scalar_one_or_none()
    if not diagram:
        raise HTTPException(
            status_code=409,
            detail=("Snapshot storage needs the diagram saved to the database. Save the diagram, then try again."),
        )

    spec = {k: v for k, v in req.spec.items() if k != "llm_results"}

    spec_size_kb = len(json.dumps(spec).encode()) / 1024
    if spec_size_kb > MAX_SPEC_SIZE_KB:
        raise HTTPException(
            status_code=413,
            detail=(f"Snapshot spec too large ({spec_size_kb:.1f} KB > {MAX_SPEC_SIZE_KB} KB)"),
        )

    existing_result = await db.execute(
        select(DiagramSnapshot)
        .where(DiagramSnapshot.diagram_id == diagram_id, DiagramSnapshot.user_id == current_user.id)
        .order_by(DiagramSnapshot.version_number.asc())
    )
    existing = existing_result.scalars().all()

    if len(existing) >= _SNAPSHOT_MAX:
        oldest = existing[0]
        await db.delete(oldest)
        await db.flush()
        for snap in existing[1:]:
            snap.version_number -= 1
        await db.flush()
        new_version = _SNAPSHOT_MAX
    else:
        new_version = len(existing) + 1

    snapshot = DiagramSnapshot(
        diagram_id=diagram_id,
        user_id=current_user.id,
        version_number=new_version,
        spec=spec,
    )
    db.add(snapshot)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        logger.warning(
            "[Snapshots] Concurrent snapshot conflict for diagram %s user %s",
            diagram_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=409,
            detail="Another snapshot was taken at the same time. Please try again.",
        ) from None
    await db.refresh(snapshot)

    logger.info(
        "[Snapshots] User %s took snapshot v%d for diagram %s",
        current_user.id,
        new_version,
        diagram_id,
    )
    org = await load_user_org(current_user)
    snapshot_mutation = await track_client_event(db, current_user, org, EVENT_DIAGRAM_SNAPSHOT)
    coins_footer = mutation_to_footer(snapshot_mutation)
    snapshot_meta = _snapshot_metadata(snapshot)
    if coins_footer.get("eligible"):
        return {**snapshot_meta.model_dump(), "thinking_coins": coins_footer}
    return snapshot_meta


@router.get("/diagrams/{diagram_id}/snapshots", response_model=SnapshotListResponse)
async def list_snapshots(
    diagram_id: str,
    request: Request,
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """
    List all snapshots for a diagram (metadata only, no spec).

    Returns snapshots ordered by version_number ascending (oldest first).
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagram_snapshots", identifier, max_requests=60, window_seconds=60)

    if not await _diagram_visible_in_cache(current_user.id, diagram_id):
        raise HTTPException(status_code=404, detail="Diagram not found")

    result = await db.execute(
        select(DiagramSnapshot)
        .where(DiagramSnapshot.diagram_id == diagram_id, DiagramSnapshot.user_id == current_user.id)
        .order_by(DiagramSnapshot.version_number.asc())
    )
    rows = result.scalars().all()
    return SnapshotListResponse(snapshots=[_snapshot_metadata(r) for r in rows])


@router.patch(
    "/diagrams/{diagram_id}/snapshots/{version_number}",
    response_model=SnapshotMetadata,
)
async def rename_snapshot(
    diagram_id: str,
    req: SnapshotRenameRequest,
    request: Request,
    version_number: int = Path(..., ge=1, le=10),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """Rename a snapshot's display title without changing its version number."""
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagram_snapshots", identifier, max_requests=60, window_seconds=60)

    if not await _diagram_visible_in_cache(current_user.id, diagram_id):
        raise HTTPException(status_code=404, detail="Diagram not found")

    snap_result = await db.execute(
        select(DiagramSnapshot).where(
            DiagramSnapshot.diagram_id == diagram_id,
            DiagramSnapshot.version_number == version_number,
            DiagramSnapshot.user_id == current_user.id,
        )
    )
    snapshot = snap_result.scalar_one_or_none()
    if not snapshot:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    title = " ".join(req.title.split())
    if not title:
        raise HTTPException(status_code=422, detail="Title is required")

    snapshot.title = title
    await db.commit()
    await db.refresh(snapshot)

    logger.info(
        "[Snapshots] User %s renamed snapshot v%d for diagram %s",
        current_user.id,
        version_number,
        diagram_id,
    )
    return _snapshot_metadata(snapshot)


@router.delete(
    "/diagrams/{diagram_id}/snapshots/{version_number}",
    response_model=SnapshotListResponse,
)
async def delete_snapshot(
    diagram_id: str,
    request: Request,
    version_number: int = Path(..., ge=1, le=10),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """
    Delete a specific snapshot and renumber remaining versions gap-free.

    Returns the updated snapshot list so the frontend can refresh badges
    without an extra round-trip.
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagram_snapshots", identifier, max_requests=60, window_seconds=60)

    if not await _diagram_visible_in_cache(current_user.id, diagram_id):
        raise HTTPException(status_code=404, detail="Diagram not found")

    snap_result = await db.execute(
        select(DiagramSnapshot).where(
            DiagramSnapshot.diagram_id == diagram_id,
            DiagramSnapshot.version_number == version_number,
            DiagramSnapshot.user_id == current_user.id,
        )
    )
    snapshot = snap_result.scalar_one_or_none()
    if not snapshot:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    await db.delete(snapshot)
    await db.flush()

    remaining_result = await db.execute(
        select(DiagramSnapshot)
        .where(DiagramSnapshot.diagram_id == diagram_id, DiagramSnapshot.user_id == current_user.id)
        .order_by(DiagramSnapshot.version_number.asc())
    )
    remaining = remaining_result.scalars().all()
    for idx, snap in enumerate(remaining, start=1):
        if snap.version_number != idx:
            snap.version_number = idx
    await db.commit()

    logger.info(
        "[Snapshots] User %s deleted snapshot v%d for diagram %s (%d remaining)",
        current_user.id,
        version_number,
        diagram_id,
        len(remaining),
    )
    return SnapshotListResponse(snapshots=[_snapshot_metadata(s) for s in remaining])


@router.post(
    "/diagrams/{diagram_id}/snapshots/{version_number}/recall",
    response_model=SnapshotRecallResponse,
)
async def recall_snapshot(
    diagram_id: str,
    request: Request,
    version_number: int = Path(..., ge=1, le=10),
    db: AsyncSession = Depends(get_async_db, scope="function"),
    current_user: User = Depends(get_current_user),
):
    """
    Return the full spec for a specific snapshot version.

    The caller is responsible for loading the returned spec into the canvas.
    This endpoint does not modify the diagram or its snapshots.
    """
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit("diagram_snapshots", identifier, max_requests=60, window_seconds=60)

    if not await _diagram_visible_in_cache(current_user.id, diagram_id):
        raise HTTPException(status_code=404, detail="Diagram not found")

    snap_result = await db.execute(
        select(DiagramSnapshot).where(
            DiagramSnapshot.diagram_id == diagram_id,
            DiagramSnapshot.version_number == version_number,
            DiagramSnapshot.user_id == current_user.id,
        )
    )
    snapshot = snap_result.scalar_one_or_none()
    if not snapshot:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    logger.info(
        "[Snapshots] User %s recalled snapshot v%d for diagram %s",
        current_user.id,
        version_number,
        diagram_id,
    )
    return SnapshotRecallResponse(
        version_number=snapshot.version_number,
        spec=snapshot.spec,
    )
