"""Bounded, server-owned COS multipart uploads for MindSchool lesson drafts."""

import asyncio
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.training_center import TrainingCenterCourse, TrainingCenterJob, TrainingCenterLesson
from services.features.training_center.course_storage import lesson_key
from services.features.training_center.curriculum import current_lessons
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.shared_catalog import MAX_LESSONS
from services.features.training_center.validate import clean_title
from services.features.training_center.zgq_outline import COURSE_ID
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, COS_SDK_ERRORS
from services.utils.tencent_cos_client import COS_BUCKET, get_cos_client, head_object

PART_BYTES = 4 * 1024 * 1024
MAX_VIDEO_BYTES = 4 * 1024**3
_UPLOAD_ERRORS = (*BACKGROUND_INFRA_ERRORS, *COS_SDK_ERRORS, KeyError)


def video_key(job: TrainingCenterJob) -> str:
    """The upload, lesson and review share one immutable UUID, never a client filename."""
    return lesson_key(job.course_id, f"{job.id}.mp4")


async def has_studio_jobs(db: AsyncSession, course_id: str) -> bool:
    """A reserved course may not become VOD or disappear before the first release."""
    return await db.scalar(select(TrainingCenterJob.id).filter_by(course_id=course_id).limit(1)) is not None


async def studio_course(db: AsyncSession, course_id: str) -> tuple[TrainingCenterCourse, int]:
    """Serialize the first COS release with edits, deletes and local VOD creation."""
    course = await db.get(TrainingCenterCourse, course_id, with_for_update=True, populate_existing=True)
    if not course:
        raise TrainingCenterError("not_found")
    lessons = (await db.scalars(select(TrainingCenterLesson).filter_by(course_id=course_id))).all()
    current = current_lessons(course, lessons)
    if course_id == COURSE_ID or any(not row.object_key or row.vod_media_id for row in current):
        raise TrainingCenterError("conflict")
    # Only a new local draft may seed a catalog entry, never a retired mirror.
    if not current and (lessons or course.status != "draft"):
        raise TrainingCenterError("conflict")
    return course, len(current)


async def create_job(
    db: AsyncSession, course_id: str, author_id: int, title: str, sort_order: int, size: int, request_id: str | None
) -> TrainingCenterJob:
    """Reserve space in this course, including files still being uploaded by teammates."""
    _, count = await studio_course(db, course_id)
    title = clean_title(title)
    # The course lock serializes retries even when the first response times out before commit.
    if request_id:
        existing = await db.scalar(
            select(TrainingCenterJob).filter_by(course_id=course_id, author_id=author_id, request_id=request_id)
        )
        if existing:
            if (existing.title, existing.sort_order, existing.size) != (title, sort_order, size):
                raise TrainingCenterError("conflict")
            return existing
    pending = await db.scalar(
        select(func.count())
        .select_from(TrainingCenterJob)
        .where(TrainingCenterJob.course_id == course_id, TrainingCenterJob.state != "released")
    )
    if count + (pending or 0) >= MAX_LESSONS:
        raise TrainingCenterError("conflict")
    job = TrainingCenterJob(
        course_id=course_id, author_id=author_id, title=title, sort_order=sort_order, size=size, request_id=request_id
    )
    db.add(job)
    await db.flush()
    job.upload_id = await asyncio.to_thread(_begin, video_key(job))
    return job


def _client() -> Any:
    client = get_cos_client()
    if client is None:
        raise TrainingCenterError("upload_failed")
    return client


def _begin(key: str) -> str:
    try:
        response = _client().create_multipart_upload(Bucket=COS_BUCKET, Key=key, ContentType="video/mp4")
        return response["UploadId"]
    except _UPLOAD_ERRORS as exc:
        raise TrainingCenterError("upload_failed") from exc


def _complete(job: TrainingCenterJob) -> bool:
    meta = head_object(video_key(job)) or {}
    return str(meta.get("Content-Length", meta.get("ContentLength"))) == str(job.size)


def _send(job: TrainingCenterJob, number: int, data: bytes, last: bool) -> str:
    request = {"Bucket": COS_BUCKET, "Key": video_key(job), "UploadId": job.upload_id}
    try:
        client = _client()
        tag = client.upload_part(**request, PartNumber=number, Body=data, EnableMD5=True)["ETag"]
        if last:
            parts = [{"PartNumber": i, "ETag": etag} for i, etag in enumerate([*job.parts, tag], 1)]
            client.complete_multipart_upload(**request, MultipartUpload={"Part": parts})
        return tag
    except _UPLOAD_ERRORS as exc:
        # A lost completion response must not strand a sealed, UUID-scoped upload.
        if last and _complete(job):
            return ""
        raise TrainingCenterError("upload_failed") from exc


async def accept_part(job: TrainingCenterJob, author_id: int, number: int, data: bytes) -> None:
    """Accept the next chunk under a job row lock; duplicates after a lost response are harmless."""
    if author_id != job.author_id:
        raise TrainingCenterError("forbidden")
    offset = (number - 1) * PART_BYTES
    if offset < job.uploaded:
        return
    if job.state != "uploading" or offset != job.uploaded:
        raise TrainingCenterError("conflict")
    if len(data) != min(PART_BYTES, job.size - offset) or (number == 1 and data[4:8] != b"ftyp"):
        raise TrainingCenterError("bad_video")
    last = offset + len(data) == job.size
    tag = await asyncio.to_thread(_send, job, number, data, last)
    job.uploaded += len(data)
    job.version += 1
    if last:
        job.state = "queued"
        job.upload_id = ""
        job.parts = []
    else:
        job.parts = [*job.parts, tag]


def abort_upload(job: TrainingCenterJob) -> None:
    """Stop COS billing for incomplete parts when an author discards an upload."""
    if job.upload_id:
        try:
            _client().abort_multipart_upload(Bucket=COS_BUCKET, Key=video_key(job), UploadId=job.upload_id)
        except _UPLOAD_ERRORS as exc:
            if not _complete(job):
                raise TrainingCenterError("upload_failed") from exc
