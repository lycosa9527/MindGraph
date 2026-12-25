"""Promote one reviewed lesson into the common catalog without replacing other courses."""

import asyncio
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.training_center import STATUS_DRAFT, STATUS_PUBLISHED, TrainingCenterJob, TrainingCenterLesson
from services.features.training_center.course_storage import course_prefix
from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.hls_publish import verify_hls
from services.features.training_center.quiz_bank import QuizBank, load_quiz, quiz_key
from services.features.training_center.shared_catalog import (
    SharedCourse,
    SharedLesson,
    catalog_for_edit,
    clear_shared_catalog_cache,
    edit_shared_course,
    published_media,
)
from services.features.training_center.studio_review import read_bank, read_captions
from services.features.training_center.studio_upload import studio_course, video_key
from services.utils.tencent_cos_client import delete_object, get_object_bytes, list_prefix, upload_bytes


@dataclass(frozen=True)
class Release:
    """A preflight snapshot; slow existing-bank checks run outside a DB transaction."""

    lesson: SharedLesson
    existing: frozenset[tuple[str, str, int]]
    captions: bytes
    bank: QuizBank
    course_status: str


def _check_visibility(course: SharedCourse | None, expected: str) -> None:
    current = course.get("status", STATUS_PUBLISHED) if course else STATUS_DRAFT
    if current != expected:
        clear_shared_catalog_cache()
        raise TrainingCenterError("conflict")


def _stems(bank: QuizBank) -> set[str]:
    return {"".join(question.stem.split()).casefold() for question in bank.questions}


def preflight(job: TrainingCenterJob, course_status: str = STATUS_DRAFT) -> Release:
    """Verify the playback package and reject repeated questions across the course."""
    if job.state != "ready":
        raise TrainingCenterError("conflict")
    catalog, _ = catalog_for_edit()
    course = next((row for row in catalog["courses"] if row["id"] == job.course_id), None)
    _check_visibility(course, course_status)
    key = video_key(job)
    if not verify_hls(key):
        raise TrainingCenterError("media_failed")
    raw, transcript = read_captions(job)
    bank = read_bank(job, transcript)
    lesson: SharedLesson = {
        "id": job.id,
        "title": job.title,
        "object_key": key,
        "duration_ms": job.duration_ms,
        "sort_order": job.sort_order,
        "status": "published",
    }
    existing = published_media(course) if course else frozenset()
    stems = _stems(bank)
    for lesson_id, object_key, duration in existing:
        if lesson_id == job.id:
            continue
        try:
            other = _stems(load_quiz(lesson_id, object_key, duration))
        except (OSError, ValueError) as exc:
            raise TrainingCenterError("bad_quiz") from exc
        if stems & other:
            raise TrainingCenterError("duplicate_question")
        stems.update(other)
    return Release(lesson, existing, raw, bank, course_status)


def _promote(course: SharedCourse, release: Release) -> None:
    """Write and verify both private sidecars before the catalog can point at them."""
    _check_visibility(course, release.course_status)
    if {row for row in published_media(course) if row[0] != release.lesson["id"]} != {
        row for row in release.existing if row[0] != release.lesson["id"]
    }:
        raise TrainingCenterError("conflict")
    lesson = release.lesson
    key = lesson["object_key"]
    previous = next((row for row in course["lessons"] if row["id"] == lesson["id"] or row["object_key"] == key), None)
    if previous and previous != lesson:
        raise TrainingCenterError("conflict")
    for path, raw, mime in (
        (f"{key[:-4]}.md", release.captions, "text/markdown"),
        (quiz_key(key), release.bank.model_dump_json().encode(), "application/json"),
    ):
        # A successful COS write followed by a failed SQL commit can be replayed,
        # but must never mutate a lesson already being watched.
        if not previous and not upload_bytes(raw, path, content_type=mime):
            raise TrainingCenterError("upload_failed")
        if get_object_bytes(path, max_bytes=len(raw) + 1) != raw:
            raise TrainingCenterError("conflict" if previous else "upload_failed")
    if not previous:
        course["lessons"].append(lesson)


async def release_job(db: AsyncSession, job: TrainingCenterJob, release: Release) -> None:
    """Insert the first lesson as a draft course; preserve visibility for subsequent lessons."""
    course, count = await studio_course(db, job.course_id)
    if course.status != release.course_status:
        raise TrainingCenterError("conflict")
    seed: SharedCourse | None = None
    if not count:
        seed = {
            "id": course.id,
            "title": course.title,
            "summary": course.summary,
            "cover_key": course.cover_key or "",
            "sort_order": course.sort_order,
            "status": "draft",
            "lessons": [],
        }
    # A simultaneous release for another course can advance the shared ETag.
    # Re-read and merge once; _promote still checks this course's preflight snapshot.
    for _ in range(2):
        if seed:
            seed["lessons"] = []
        result = await asyncio.to_thread(
            edit_shared_course, course.id, lambda current: _promote(current, release), create=seed
        )
        if result == "updated":
            break
    else:
        raise TrainingCenterError("catalog_unavailable")
    if not await db.get(TrainingCenterLesson, job.id):
        db.add(TrainingCenterLesson(course_id=course.id, **release.lesson))
    job.state = "released"
    job.version += 1


def clean_discarded(course_id: str, job_id: str) -> None:
    """Best-effort reclamation after discard. Never remove a shared lesson or a reused cover."""
    key = f"{course_prefix(course_id)}{job_id}"
    try:
        catalog, _ = catalog_for_edit()
    except TrainingCenterError:
        return
    if any(
        row["object_key"] == f"{key}.mp4" or row["id"] == job_id
        for course in catalog["courses"]
        for row in course["lessons"]
    ):
        return
    for prefix in (f"{key}/", f"{course_prefix(course_id)}studio/{job_id}/"):
        for item in list_prefix(prefix):
            if item["key"].startswith(prefix):
                delete_object(item["key"])
    for suffix in (".mp4", ".md", ".quiz.json"):
        delete_object(key + suffix)
