"""Showcase routes: withdraw, delist, delete, engagement, and review."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.functions import count as sa_count

from config.database import get_async_db
from models.domain.auth import User
from models.domain.showcase import ShowcasePost, ShowcasePostFavorite, ShowcasePostLike
from services.monitoring.module_activity import schedule_module_activity
from services.redis.cache import redis_showcase_cache as showcase_cache
from services.utils.error_types import DATABASE_ERRORS
from utils.auth import get_current_user
from utils.db.rls_context import RlsContext, apply_rls_context_async, scoped_rls_context

from .common import (
    CaseReviewBody,
    _adjust_approved_post_likes_count,
    _format_post,
    _load_post_for_format,
    _review_case_post_handler,
    _validate_post_id,
)
from .permissions import (
    can_expert_recommend,
    can_review_case,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/posts/{post_id}/like")
async def toggle_like(
    post_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Toggle like on an approved case and return updated count."""
    _validate_post_id(post_id)
    try:
        # Row locks require the post UPDATE policy. Restore user RLS before
        # touching likes, and keep the lock through the counter update.
        async with scoped_rls_context(db, RlsContext.system_bootstrap()):
            approved = await db.scalar(
                select(ShowcasePost.id)
                .where(ShowcasePost.id == post_id, ShowcasePost.status == "approved")
                .with_for_update(key_share=True)
            )
        if approved is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

        removed = await db.scalar(
            delete(ShowcasePostLike)
            .where(ShowcasePostLike.post_id == post_id, ShowcasePostLike.user_id == current_user.id)
            .returning(ShowcasePostLike.id)
        )
        liked = removed is None
        if liked:
            await db.execute(insert(ShowcasePostLike).values(post_id=post_id, user_id=current_user.id))
        likes_count = await _adjust_approved_post_likes_count(db, post_id, 1 if liked else -1)
        if likes_count is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        await db.commit()
    except (HTTPException, *DATABASE_ERRORS):
        await db.rollback()
        raise

    await showcase_cache.invalidate_post(post_id)
    schedule_module_activity(
        user=current_user,
        module="showcase",
        redis_activity_type="showcase",
        details={"post_id": post_id, "action": "like", "liked": liked},
        detail=f"like post={post_id} liked={liked}",
        usage_source="mindgraph",
        usage_action="showcase_engage",
        title=f"like:{post_id}",
        prompt_preview=f"{'liked' if liked else 'unliked'} {post_id}",
    )
    return {"liked": liked, "likes_count": likes_count}


@router.post("/posts/{post_id}/favorite")
async def toggle_favorite(
    post_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Toggle favorite on an approved case."""
    _validate_post_id(post_id)
    post = (await db.execute(select(ShowcasePost).where(ShowcasePost.id == post_id))).scalar_one_or_none()
    if not post or post.status != "approved":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    existing = (
        await db.execute(
            select(ShowcasePostFavorite).where(
                ShowcasePostFavorite.post_id == post_id,
                ShowcasePostFavorite.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()

    if existing:
        await db.delete(existing)
        favorited = False
    else:
        db.add(ShowcasePostFavorite(post_id=post_id, user_id=current_user.id))
        favorited = True

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        favorited = True
    except DATABASE_ERRORS as exc:
        await db.rollback()
        logger.exception("[Showcase] Failed to toggle favorite for post %s", post_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update favorite",
        ) from exc

    await showcase_cache.invalidate_post(post_id)
    return {"favorited": favorited}


@router.post("/posts/{post_id}/recommend")
async def toggle_expert_recommend(
    post_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Toggle expert-recommended flag on an approved case."""
    _validate_post_id(post_id)
    if not await can_expert_recommend(db, current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot recommend cases")

    post = (await db.execute(select(ShowcasePost).where(ShowcasePost.id == post_id))).scalar_one_or_none()
    if not post or post.status != "approved":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    now = datetime.now(UTC)
    panel_ctx = RlsContext.panel_superadmin(current_user)
    await apply_rls_context_async(db, panel_ctx)

    if post.is_expert_recommended:
        post.is_expert_recommended = False
        post.expert_recommended_by = None
        post.expert_recommended_at = None
    else:
        post.is_expert_recommended = True
        post.expert_recommended_by = current_user.id
        post.expert_recommended_at = now

    try:
        await db.commit()
    except DATABASE_ERRORS as exc:
        await db.rollback()
        logger.error("[Showcase] Expert recommend toggle failed for %s: %s", post_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update recommendation",
        ) from exc

    await showcase_cache.invalidate_post(post_id)

    with db.no_autoflush:
        refreshed = await _load_post_for_format(db, post_id)
        payload_post = await _format_post(refreshed, current_user, db)
    return {
        "is_expert_recommended": refreshed.is_expert_recommended,
        "post": payload_post,
    }


@router.post("/posts/{post_id}/review")
async def review_post(
    post_id: str,
    body: CaseReviewBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Approve or reject a pending case (reviewer endpoint)."""
    return await _review_case_post_handler(post_id, body, current_user, db)


@router.get("/pending/count")
async def pending_count(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """Return pending and rejected case counts for reviewers."""
    if not await can_review_case(db, current_user):
        return {"count": 0, "pending": 0, "rejected": 0}
    pending = (
        await db.execute(select(sa_count()).select_from(ShowcasePost).where(ShowcasePost.status == "pending"))
    ).scalar_one()
    rejected = (
        await db.execute(select(sa_count()).select_from(ShowcasePost).where(ShowcasePost.status == "rejected"))
    ).scalar_one()
    return {"count": pending, "pending": pending, "rejected": rejected}
