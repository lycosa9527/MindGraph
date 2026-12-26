"""
Attribute Tencent COS object bytes to schools for resource-space usage.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import config
from models.domain.auth import User
from models.domain.diagrams import Diagram
from models.domain.generation_preview_link import GenerationPreviewLink
from models.domain.knowledge_space import KnowledgeDocument, KnowledgeSpace
from models.domain.mind_classroom import MindClassroomJob, MindClassroomSlide
from models.domain.mindmate_seminar import MindmateSeminarBackgroundFile, MindmateSeminarSession
from models.domain.showcase import ShowcasePost
from models.domain.training import TrainingCourse, TrainingCourseAsset
from models.domain.workshop_chat import FileAttachment
from models.domain.zhihui import ZhihuiGeneration
from services.auth.org_mindmate_avatar_cos import mindmate_avatar_prefix
from services.auth.user_avatar_image import user_avatar_object_key
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, COS_SDK_ERRORS
from services.utils.tencent_cos_client import cos_credentials_configured, list_prefix
from utils.db.session_open import release_open_transaction

logger = logging.getLogger(__name__)

_USER_AVATAR_RE = re.compile(r"^users/(?P<user_id>\d+)\.png$")
_ORG_AVATAR_RE = re.compile(r"^orgs/(?P<org_id>\d+)/avatar\.(?:png|gif)$")
_LEARNING_SPACE_RE = re.compile(r"^(?P<user_id>\d+)/")
_COURSE_RESOURCE_RE = re.compile(r"^(?P<user_id>\d+)/")
_SHOWCASE_POST_RE = re.compile(r"^showcase/posts/(?P<post_id>[0-9a-fA-F-]{8,36})/")
_ZHIHUI_GENERATION_RE = re.compile(r"^zhihui/generations/(?P<generation_id>[0-9a-fA-F-]{8,36})\.")
_CLASSROOM_SLIDE_RE = re.compile(r"^mind_classroom/generations/(?P<slide_id>[0-9a-fA-F-]{8,36})\.")
_CLASSROOM_TRANSCRIPT_USER_RE = re.compile(r"^mind_classroom/transcripts/(?P<user_id>\d+)/")
_CLASSROOM_TRANSCRIPT_JOB_RE = re.compile(r"^mind_classroom/transcripts/(?P<job_id>[0-9a-fA-F-]{8,36})\.md$")
_DOCUMENT_MD_RE = re.compile(r"^(?P<object_id>[0-9a-fA-F]{32})\.md$")
_DINGTALK_TEMP_RE = re.compile(r"^dingtalk/dingtalk_(?P<preview_id>[a-f0-9]{8})_\d+\.png$", re.IGNORECASE)
_DIAGRAM_TEMP_RE = re.compile(r"^diagram/diagram_(?P<diagram_hex>[a-f0-9]{32})\.png$", re.IGNORECASE)
_PREVIEW_SUFFIX = ".preview.pdf"


def _relative_key(full_key: str, prefix: str) -> str | None:
    """Strip a COS feature prefix from a full object key."""
    cleaned_prefix = prefix.strip().strip("/")
    cleaned_key = full_key.strip().lstrip("/")
    if not cleaned_prefix:
        return cleaned_key or None
    marker = cleaned_prefix + "/"
    if not cleaned_key.startswith(marker):
        return None
    relative = cleaned_key[len(marker) :]
    return relative or None


def parse_user_avatar_user_id(full_key: str, prefix: str) -> int | None:
    """User id encoded in a photo-avatar object key."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    match = _USER_AVATAR_RE.fullmatch(relative)
    if match is None:
        return None
    return int(match.group("user_id"))


def parse_org_avatar_org_id(full_key: str, prefix: str) -> int | None:
    """Organization id encoded in a MindMate avatar object key."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    match = _ORG_AVATAR_RE.fullmatch(relative)
    if match is None:
        return None
    return int(match.group("org_id"))


def parse_learning_space_user_id(full_key: str, prefix: str) -> int | None:
    """Uploader user id encoded in a Learning Space image key."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    match = _LEARNING_SPACE_RE.match(relative)
    if match is None:
        return None
    return int(match.group("user_id"))


def parse_course_resource_user_id(full_key: str, prefix: str) -> int | None:
    """Uploader user id encoded in a course-resource object key."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    match = _COURSE_RESOURCE_RE.match(relative)
    if match is None:
        return None
    return int(match.group("user_id"))


def parse_showcase_post_id(full_key: str, prefix: str) -> str | None:
    """Showcase post id encoded in a media object key."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    match = _SHOWCASE_POST_RE.match(relative)
    if match is None:
        return None
    return match.group("post_id")


def parse_zhihui_generation_id(full_key: str, prefix: str) -> str | None:
    """ZhiHui generation id encoded in an image object key."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    match = _ZHIHUI_GENERATION_RE.match(relative)
    if match is None:
        return None
    return match.group("generation_id")


def parse_classroom_slide_id(full_key: str, prefix: str) -> str | None:
    """Mind Classroom slide id encoded in an image object key."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    match = _CLASSROOM_SLIDE_RE.match(relative)
    if match is None:
        return None
    return match.group("slide_id")


def parse_classroom_transcript_owner(full_key: str, prefix: str) -> tuple[str, str] | None:
    """Owner kind and id for a classroom transcript key: user or job."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    user_match = _CLASSROOM_TRANSCRIPT_USER_RE.match(relative)
    if user_match is not None:
        return "user", user_match.group("user_id")
    job_match = _CLASSROOM_TRANSCRIPT_JOB_RE.fullmatch(relative)
    if job_match is None:
        return None
    return "job", job_match.group("job_id")


def parse_workshop_logical_key(full_key: str, prefix: str) -> str | None:
    """Logical workshop attachment key under the workshop prefix."""
    return _relative_key(full_key, prefix)


def parse_training_logical_key(full_key: str, prefix: str) -> str | None:
    """Logical 校本培训 asset key under the training prefix."""
    return _relative_key(full_key, prefix)


def normalize_logical_key(stored_key: str, prefix: str) -> str | None:
    """Strip a feature prefix or legacy disk path from a stored logical key."""
    cleaned = stored_key.strip().lstrip("/")
    if not cleaned or cleaned.startswith("static/"):
        return None
    relative = _relative_key(cleaned, prefix)
    if relative is not None:
        return relative
    return cleaned


def parse_dingtalk_preview_id(full_key: str, prefix: str) -> str | None:
    """DingTalk generate preview id encoded in a temp-image object key."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    match = _DINGTALK_TEMP_RE.fullmatch(relative)
    if match is None:
        return None
    return match.group("preview_id").lower()


def parse_diagram_preview_hex(full_key: str, prefix: str) -> str | None:
    """Diagram UUID hex encoded in a seminar canvas-share preview key."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    match = _DIAGRAM_TEMP_RE.fullmatch(relative)
    if match is None:
        return None
    return match.group("diagram_hex").lower()


def seminar_logical_key_from_object(full_key: str, prefix: str) -> str | None:
    """Logical seminar key, stripping a preview-PDF suffix when present."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        return None
    if relative.endswith(_PREVIEW_SUFFIX):
        return relative[: -len(_PREVIEW_SUFFIX)]
    return relative


def parse_document_markdown_object_id(full_key: str, prefix: str) -> str | None:
    """UUID object id for a Document Summary converted-markdown object."""
    relative = _relative_key(full_key, prefix)
    if relative is None:
        cleaned = full_key.strip().lstrip("/")
        relative = cleaned.rsplit("/", 1)[-1] if cleaned else None
    elif "/" in relative:
        relative = relative.rsplit("/", 1)[-1]
    if not relative:
        return None
    match = _DOCUMENT_MD_RE.fullmatch(relative)
    if match is None:
        return None
    return match.group("object_id").lower()


def _avatar_prefix() -> str:
    """COS prefix for user photo avatars."""
    sample = user_avatar_object_key(0)
    return sample.rsplit("/", 2)[0]


def _list_prefix_safe(prefix: str) -> list[dict[str, Any]]:
    """List COS objects under prefix; empty when COS is unavailable."""
    if not prefix or not cos_credentials_configured():
        return []
    try:
        return list_prefix(prefix)
    except (*BACKGROUND_INFRA_ERRORS, *COS_SDK_ERRORS) as exc:
        logger.debug("COS list failed prefix=%s: %s", prefix, exc)
        return []


async def _user_org_map(db: AsyncSession) -> dict[int, int]:
    """Map user id to organization id for attributed members."""
    stmt = select(User.id, User.organization_id).where(User.organization_id.isnot(None))
    rows = (await db.execute(stmt)).all()
    mapping: dict[int, int] = {}
    for user_id, org_id in rows:
        if org_id is None:
            continue
        mapping[int(user_id)] = int(org_id)
    return mapping


async def _seminar_key_org_map(db: AsyncSession) -> dict[str, int]:
    """Map seminar logical storage keys to organization ids."""
    stmt = (
        select(
            MindmateSeminarBackgroundFile.storage_key,
            MindmateSeminarSession.organization_id,
            User.organization_id,
        )
        .join(
            MindmateSeminarSession,
            MindmateSeminarBackgroundFile.session_id == MindmateSeminarSession.id,
        )
        .join(User, MindmateSeminarSession.owner_user_id == User.id)
    )
    mapping: dict[str, int] = {}
    for storage_key, session_org, owner_org in (await db.execute(stmt)).all():
        org_id = session_org if session_org is not None else owner_org
        if org_id is None or not storage_key:
            continue
        logical = normalize_logical_key(str(storage_key), config.COS_SEMINAR_PREFIX)
        if logical is None:
            continue
        mapping[logical] = int(org_id)
    return mapping


async def _workshop_key_org_map(db: AsyncSession) -> dict[str, int]:
    """Map workshop attachment logical keys to uploader organization ids."""
    stmt = (
        select(FileAttachment.file_path, User.organization_id)
        .join(User, FileAttachment.uploader_id == User.id)
        .where(User.organization_id.isnot(None))
    )
    mapping: dict[str, int] = {}
    for file_path, org_id in (await db.execute(stmt)).all():
        if org_id is None or not file_path:
            continue
        logical = normalize_logical_key(str(file_path), config.COS_WORKSHOP_PREFIX)
        if logical is None:
            continue
        mapping[logical] = int(org_id)
    return mapping


async def _preview_link_org_map(db: AsyncSession) -> dict[str, int]:
    """Map DingTalk preview ids to organization ids."""
    stmt = select(
        GenerationPreviewLink.preview_id,
        GenerationPreviewLink.organization_id,
        User.organization_id,
    ).outerjoin(User, GenerationPreviewLink.user_id == User.id)
    mapping: dict[str, int] = {}
    for preview_id, link_org, user_org in (await db.execute(stmt)).all():
        org_id = link_org if link_org is not None else user_org
        if org_id is None or not preview_id:
            continue
        mapping[str(preview_id).lower()] = int(org_id)
    return mapping


async def _diagram_hex_org_map(db: AsyncSession) -> dict[str, int]:
    """Map diagram UUID hex (no dashes) to organization ids."""
    stmt = (
        select(Diagram.id, User.organization_id)
        .join(User, Diagram.user_id == User.id)
        .where(User.organization_id.isnot(None))
    )
    mapping: dict[str, int] = {}
    for diagram_id, org_id in (await db.execute(stmt)).all():
        if org_id is None or not diagram_id:
            continue
        mapping[str(diagram_id).replace("-", "").lower()] = int(org_id)
    return mapping


async def _training_key_org_map(db: AsyncSession) -> dict[str, int]:
    """Map school-owned 校本培训 logical keys to organization ids."""
    stmt = (
        select(TrainingCourseAsset.logical_key, User.organization_id)
        .join(TrainingCourse, TrainingCourseAsset.course_id == TrainingCourse.id)
        .join(User, TrainingCourse.owner_id == User.id)
        .where(
            User.organization_id.isnot(None),
            TrainingCourse.is_system.is_(False),
        )
    )
    mapping: dict[str, int] = {}
    for logical_key, org_id in (await db.execute(stmt)).all():
        if org_id is None or not logical_key:
            continue
        logical = normalize_logical_key(str(logical_key), config.COS_TRAINING_PREFIX)
        if logical is None:
            continue
        mapping[logical] = int(org_id)
    return mapping


async def _showcase_post_org_map(db: AsyncSession) -> dict[str, int]:
    """Map showcase post ids to the author's organization."""
    stmt = (
        select(ShowcasePost.id, User.organization_id)
        .join(User, ShowcasePost.author_id == User.id)
        .where(User.organization_id.isnot(None))
    )
    rows = (await db.execute(stmt)).all()
    mapping: dict[str, int] = {}
    for post_id, org_id in rows:
        if org_id is None:
            continue
        mapping[str(post_id)] = int(org_id)
    return mapping


async def _zhihui_generation_org_map(db: AsyncSession) -> dict[str, int]:
    """Map ZhiHui generation ids to organization ids."""
    stmt = select(
        ZhihuiGeneration.id,
        ZhihuiGeneration.organization_id,
        User.organization_id,
    ).outerjoin(User, ZhihuiGeneration.user_id == User.id)
    mapping: dict[str, int] = {}
    for generation_id, generation_org, user_org in (await db.execute(stmt)).all():
        org_id = generation_org if generation_org is not None else user_org
        if org_id is None:
            continue
        mapping[str(generation_id)] = int(org_id)
    return mapping


def _metadata_object_id(metadata: object) -> str | None:
    """Document Summary object id from stored metadata."""
    if not isinstance(metadata, dict):
        return None
    raw_id = metadata.get("object_id")
    if isinstance(raw_id, str) and raw_id.strip():
        return raw_id.strip().lower()
    cos_key = metadata.get("cos_key")
    if isinstance(cos_key, str) and cos_key.strip():
        return parse_document_markdown_object_id(cos_key, "")
    return None


async def _document_markdown_org_map(db: AsyncSession) -> dict[str, int]:
    """Map converted-markdown object ids to organization ids."""
    stmt = (
        select(KnowledgeDocument.doc_metadata, User.organization_id)
        .join(KnowledgeSpace, KnowledgeDocument.space_id == KnowledgeSpace.id)
        .join(User, KnowledgeSpace.user_id == User.id)
        .where(User.organization_id.isnot(None))
    )
    mapping: dict[str, int] = {}
    for metadata, org_id in (await db.execute(stmt)).all():
        object_id = _metadata_object_id(metadata)
        if object_id is None or org_id is None:
            continue
        mapping[object_id] = int(org_id)
    return mapping


async def _classroom_job_org_map(db: AsyncSession) -> dict[str, int]:
    """Map Mind Classroom job ids to organization ids."""
    stmt = select(
        MindClassroomJob.id,
        MindClassroomJob.organization_id,
        User.organization_id,
    ).join(User, MindClassroomJob.user_id == User.id)
    mapping: dict[str, int] = {}
    for job_id, job_org, user_org in (await db.execute(stmt)).all():
        org_id = job_org if job_org is not None else user_org
        if org_id is None:
            continue
        mapping[str(job_id)] = int(org_id)
    return mapping


async def _classroom_slide_org_map(db: AsyncSession) -> dict[str, int]:
    """Map Mind Classroom slide ids to organization ids."""
    stmt = (
        select(
            MindClassroomSlide.id,
            MindClassroomJob.organization_id,
            User.organization_id,
        )
        .join(MindClassroomJob, MindClassroomSlide.job_id == MindClassroomJob.id)
        .join(User, MindClassroomSlide.user_id == User.id)
    )
    mapping: dict[str, int] = {}
    for slide_id, job_org, user_org in (await db.execute(stmt)).all():
        org_id = job_org if job_org is not None else user_org
        if org_id is None:
            continue
        mapping[str(slide_id)] = int(org_id)
    return mapping


def _add_bytes(target: dict[int, dict[str, int]], org_id: int, field: str, size: int) -> None:
    """Add object bytes to one organization's COS breakdown."""
    if org_id <= 0 or size <= 0:
        return
    bucket = target[org_id]
    bucket[field] = bucket.get(field, 0) + size


def _empty_cos_breakdown() -> dict[str, int]:
    """Zeroed COS byte fields."""
    return {
        "avatars_bytes": 0,
        "org_avatars_bytes": 0,
        "learning_space_bytes": 0,
        "course_resource_bytes": 0,
        "seminar_cos_bytes": 0,
        "workshop_cos_bytes": 0,
        "training_cos_bytes": 0,
        "showcase_bytes": 0,
        "zhihui_bytes": 0,
        "classroom_bytes": 0,
        "temp_images_bytes": 0,
        "knowledge_markdown_bytes": 0,
    }


async def org_cos_storage_by_org(db: AsyncSession) -> dict[int, dict[str, int]]:
    """
    Attribute current-environment COS objects to schools.

    Shared catalogs (training-center videos, clip-teaching), backups, and
    login media stay platform-wide and are omitted.
    """
    if not cos_credentials_configured():
        return {}
    if os.getenv("PYTEST_CURRENT_TEST"):
        return {}

    user_org = await _user_org_map(db)
    seminar_org = await _seminar_key_org_map(db)
    workshop_org = await _workshop_key_org_map(db)
    training_org = await _training_key_org_map(db)
    showcase_org = await _showcase_post_org_map(db)
    zhihui_org = await _zhihui_generation_org_map(db)
    classroom_org = await _classroom_slide_org_map(db)
    classroom_job_org = await _classroom_job_org_map(db)
    document_org = await _document_markdown_org_map(db)
    preview_org = await _preview_link_org_map(db)
    diagram_org = await _diagram_hex_org_map(db)

    prefixes = {
        "avatars": _avatar_prefix(),
        "org_avatars": mindmate_avatar_prefix(),
        "learning_space": config.COS_LEARNING_SPACE_PREFIX,
        "course_resources": config.COS_COURSE_RESOURCE_PREFIX,
        "seminar": config.COS_SEMINAR_PREFIX,
        "workshop": config.COS_WORKSHOP_PREFIX,
        "training": config.COS_TRAINING_PREFIX,
        "showcase": config.COS_SHOWCASE_PREFIX,
        "zhihui": config.COS_ZHIHUI_PREFIX,
        "temp_images": config.COS_TEMP_IMAGES_PREFIX,
        "documents": config.COS_DOCUMENTS_PREFIX,
    }
    await release_open_transaction(db)
    names = tuple(prefixes)
    listed_values = await asyncio.gather(*[asyncio.to_thread(_list_prefix_safe, prefixes[name]) for name in names])
    listed = dict(zip(names, listed_values, strict=True))

    totals: dict[int, dict[str, int]] = defaultdict(_empty_cos_breakdown)

    for item in listed["avatars"]:
        user_id = parse_user_avatar_user_id(str(item.get("key") or ""), prefixes["avatars"])
        org_id = user_org.get(user_id or 0)
        if org_id is not None:
            _add_bytes(totals, org_id, "avatars_bytes", int(item.get("size") or 0))

    for item in listed["org_avatars"]:
        org_id = parse_org_avatar_org_id(str(item.get("key") or ""), prefixes["org_avatars"])
        if org_id is not None:
            _add_bytes(totals, org_id, "org_avatars_bytes", int(item.get("size") or 0))

    for item in listed["learning_space"]:
        user_id = parse_learning_space_user_id(str(item.get("key") or ""), prefixes["learning_space"])
        org_id = user_org.get(user_id or 0)
        if org_id is not None:
            _add_bytes(totals, org_id, "learning_space_bytes", int(item.get("size") or 0))

    for item in listed["course_resources"]:
        user_id = parse_course_resource_user_id(str(item.get("key") or ""), prefixes["course_resources"])
        org_id = user_org.get(user_id or 0)
        if org_id is not None:
            _add_bytes(totals, org_id, "course_resource_bytes", int(item.get("size") or 0))

    for item in listed["seminar"]:
        logical = seminar_logical_key_from_object(str(item.get("key") or ""), prefixes["seminar"])
        if logical is None:
            continue
        org_id = seminar_org.get(logical)
        if org_id is not None:
            _add_bytes(totals, org_id, "seminar_cos_bytes", int(item.get("size") or 0))

    for item in listed["workshop"]:
        logical = parse_workshop_logical_key(str(item.get("key") or ""), prefixes["workshop"])
        org_id = workshop_org.get(logical or "")
        if org_id is not None:
            _add_bytes(totals, org_id, "workshop_cos_bytes", int(item.get("size") or 0))

    for item in listed["training"]:
        logical = parse_training_logical_key(str(item.get("key") or ""), prefixes["training"])
        org_id = training_org.get(logical or "")
        if org_id is not None:
            _add_bytes(totals, org_id, "training_cos_bytes", int(item.get("size") or 0))

    for item in listed["showcase"]:
        post_id = parse_showcase_post_id(str(item.get("key") or ""), prefixes["showcase"])
        org_id = showcase_org.get(post_id or "")
        if org_id is not None:
            _add_bytes(totals, org_id, "showcase_bytes", int(item.get("size") or 0))

    for item in listed["zhihui"]:
        key = str(item.get("key") or "")
        size = int(item.get("size") or 0)
        generation_id = parse_zhihui_generation_id(key, prefixes["zhihui"])
        if generation_id is not None:
            org_id = zhihui_org.get(generation_id)
            if org_id is not None:
                _add_bytes(totals, org_id, "zhihui_bytes", size)
            continue
        slide_id = parse_classroom_slide_id(key, prefixes["zhihui"])
        if slide_id is not None:
            org_id = classroom_org.get(slide_id)
            if org_id is not None:
                _add_bytes(totals, org_id, "classroom_bytes", size)
            continue
        transcript = parse_classroom_transcript_owner(key, prefixes["zhihui"])
        if transcript is None:
            continue
        owner_kind, owner_id = transcript
        if owner_kind == "user":
            org_id = user_org.get(int(owner_id))
        else:
            org_id = classroom_job_org.get(owner_id)
        if org_id is not None:
            _add_bytes(totals, org_id, "classroom_bytes", size)

    for item in listed["temp_images"]:
        key = str(item.get("key") or "")
        size = int(item.get("size") or 0)
        preview_id = parse_dingtalk_preview_id(key, prefixes["temp_images"])
        if preview_id is not None:
            org_id = preview_org.get(preview_id)
            if org_id is not None:
                _add_bytes(totals, org_id, "temp_images_bytes", size)
            continue
        diagram_hex = parse_diagram_preview_hex(key, prefixes["temp_images"])
        org_id = diagram_org.get(diagram_hex or "")
        if org_id is not None:
            _add_bytes(totals, org_id, "temp_images_bytes", size)

    for item in listed["documents"]:
        object_id = parse_document_markdown_object_id(str(item.get("key") or ""), prefixes["documents"])
        org_id = document_org.get(object_id or "")
        if org_id is not None:
            _add_bytes(totals, org_id, "knowledge_markdown_bytes", int(item.get("size") or 0))

    return dict(totals)
