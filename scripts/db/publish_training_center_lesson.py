#!/usr/bin/env python3
"""
Stage training-center media in the shared COS catalog, then release verified lessons.

The object is ``shared/training-center/lessons/<course-id>/<name>.mp4``. The catalog is
``shared/training-center/catalog.json``. Neither key uses the per-server
COS prefix, so dev, test, and production play the same file.

Usage (repo root, WSL + conda)::

  python scripts/db/publish_training_center_lesson.py \\
    --zgq-dir "/mnt/c/Users/roywa/Videos/ZGQ成片"

  python scripts/db/publish_training_center_lesson.py \\
    --file "/mnt/c/Users/roywa/Videos/ZGQ成片/第1讲01.mp4" \\
    --hls-dir /tmp/mg-chapter-01-hls

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

try:
    from _path_setup import project_root
except ModuleNotFoundError:
    from scripts.db._path_setup import project_root

from services.features.training_center.course_storage import lesson_key, media_course_id
from services.features.training_center.hls_publish import content_length, pack_hls, upload_hls, verify_hls
from services.features.training_center.quiz_bank import load_quiz
from services.features.training_center.shared_catalog import (
    CATALOG_OBJECT_KEY,
    SharedCourse,
    edit_shared_course,
    parse_shared_catalog,
)
from services.features.training_center.studio_media import video_duration_ms
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS
from services.utils.tencent_cos_client import (
    cos_credentials_configured,
    get_object_bytes,
    head_object,
    upload_bytes,
    upload_file,
)

_COURSE_ID = COURSE_ID
_LESSON_ID = SECTIONS[0].lesson_id
_COURSE_TITLE = "创新教学设计与思维发展"
_DURATION_TOLERANCE_MS = 1500


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="Local MP4 to upload")
    source.add_argument("--zgq-dir", type=Path, help="Upload every listed ZGQ cut from this folder")
    source.add_argument(
        "--release-lesson",
        action="append",
        metavar="UUID",
        help="Verify and publish a staged lesson; repeat for a batch",
    )
    parser.add_argument("--course-title", default=_COURSE_TITLE)
    parser.add_argument("--lesson-title", default=SECTIONS[0].title)
    parser.add_argument("--course-id", default=_COURSE_ID)
    parser.add_argument("--lesson-id", default=_LESSON_ID)
    parser.add_argument("--object-key", help="Optional MP4 key within this course's own directory")
    parser.add_argument("--sort-order", type=int, default=None)
    parser.add_argument(
        "--hls-dir",
        type=Path,
        default=None,
        help="Pack this MP4 into encrypted HLS here, then upload it",
    )
    args = parser.parse_args()
    if args.release_lesson:
        return args
    if args.zgq_dir is not None:
        if args.course_id != _COURSE_ID or args.lesson_id != _LESSON_ID or args.object_key is not None:
            parser.error("--zgq-dir uses the fixed ZGQ course, lesson IDs and object keys")
        return args
    if args.course_id != _COURSE_ID and args.lesson_id == _LESSON_ID:
        parser.error("Provide a unique --lesson-id for the new course")
    if args.object_key is None:
        try:
            args.object_key = default_object_key(args.course_id, args.lesson_id)
        except ValueError as exc:
            parser.error(str(exc))
    return args


def default_object_key(course_id: str, lesson_id: str) -> str:
    """Reuse the published ZGQ filenames; new lessons default to their stable IDs."""
    if course_id == _COURSE_ID:
        for section in SECTIONS:
            if section.lesson_id == lesson_id:
                return section.object_key
    return lesson_key(course_id, f"{lesson_id}.mp4")


def _load_catalog() -> tuple[dict[str, object], str | None]:
    meta = head_object(CATALOG_OBJECT_KEY) or {}
    etag = meta.get("ETag") or meta.get("Etag")
    raw = get_object_bytes(CATALOG_OBJECT_KEY, log_prefix="[TrainingCenter]", raise_on_error=True)
    if raw is None and not meta:
        return {"updated_at": "", "courses": []}, None
    if not raw or not etag:
        raise ValueError("Cannot verify catalog version")
    parsed = parse_shared_catalog(raw)
    if parsed != json.loads(raw):
        raise ValueError("Refusing to discard unknown or invalid course metadata")
    return {"updated_at": parsed["updated_at"], "courses": parsed["courses"]}, etag


def _merge(catalog: dict[str, object], args: argparse.Namespace, duration_ms: int) -> dict[str, object]:
    courses = catalog.get("courses")
    rows: list[dict[str, object]] = list(courses) if isinstance(courses, list) else []
    course = next((row for row in rows if isinstance(row, dict) and row.get("id") == args.course_id), None)
    if course is None:
        course = {
            "id": args.course_id,
            "title": args.course_title,
            "summary": "",
            "cover_key": "",
            "status": "draft",
            "sort_order": 0,
            "lessons": [],
        }
        rows.append(course)
    lessons = course.get("lessons")
    lesson_rows: list[dict[str, object]] = list(lessons) if isinstance(lessons, list) else []
    lesson = next((row for row in lesson_rows if isinstance(row, dict) and row.get("id") == args.lesson_id), None)
    order = 0
    requested = getattr(args, "sort_order", None)
    if isinstance(requested, int) and not isinstance(requested, bool) and 0 <= requested <= 1000:
        order = requested
    elif isinstance(lesson, dict):
        raw_order = lesson.get("sort_order", 0)
        if isinstance(raw_order, int) and not isinstance(raw_order, bool):
            order = raw_order
    body: dict[str, object] = {
        **(lesson or {}),
        "id": args.lesson_id,
        "title": args.lesson_title,
        "object_key": args.object_key,
        "duration_ms": duration_ms,
        "sort_order": order,
    }
    outline = course.get("outline")
    if isinstance(outline, list):
        for index, item in enumerate(outline):
            if item["id"] == args.lesson_id:
                item["duration_ms"] = duration_ms
                body.update(title=item["title"], sort_order=index)
                break
    if not lesson or lesson.get("object_key") != args.object_key or lesson.get("duration_ms") != duration_ms:
        body["status"] = "draft"
    if lesson is None:
        lesson_rows.append(body)
    else:
        lesson_rows[lesson_rows.index(lesson)] = body
    course["lessons"] = lesson_rows
    return {
        "updated_at": datetime.now(UTC).isoformat(timespec="microseconds"),
        "courses": rows,
    }


def _release(course_id: str, lesson_ids: list[str]) -> int:
    """Publish selected lessons in one conditional write, leaving course visibility to the author."""

    def edit(course: SharedCourse) -> None:
        lessons = {row["id"]: row for row in course["lessons"]}
        requested = set(lesson_ids)
        if not requested.issubset(lessons):
            raise ValueError("Unknown lesson ID for this course")
        stems: set[str] = set()
        for key, row in lessons.items():
            if key not in requested and row.get("status", "published") != "published":
                continue
            if key in requested and not verify_hls(row["object_key"], read=get_object_bytes, head=head_object):
                raise ValueError(f"Missing HLS media for {key}")
            bank = load_quiz(key, row["object_key"], row["duration_ms"])
            for question in bank.questions:
                stem = "".join(question.stem.split()).casefold()
                if stem in stems:
                    raise ValueError(f"Duplicate quiz question in {key}")
                stems.add(stem)
            if key in requested:
                row["status"] = "published"

    try:
        if edit_shared_course(course_id, edit) != "updated":
            raise ValueError("Course unavailable or catalog changed")
    except (OSError, ValueError) as exc:
        print(f"Cannot release lessons: {exc}", file=sys.stderr)
        return 1
    print(f"Published {len(set(lesson_ids))} lessons; course visibility unchanged")
    return 0


def _durations_match(directory: Path) -> bool:
    """Every listed file must be the cut whose length is already on the syllabus."""
    for section in SECTIONS:
        path = directory / section.source
        try:
            duration_ms = video_duration_ms(path)
        except (OSError, RuntimeError) as exc:
            print(exc, file=sys.stderr)
            return False
        if abs(duration_ms - section.duration_ms) > _DURATION_TOLERANCE_MS:
            print(
                f"Duration mismatch {section.source} file={duration_ms} list={section.duration_ms}",
                file=sys.stderr,
            )
            return False
        print(f"Match {section.source} duration_ms={duration_ms}")
    return True


def _publish_zgq(directory: Path) -> int:
    """Upload the syllabus cuts in order. Files that are not on the list stay local."""
    if not directory.is_dir():
        print(f"Folder not found: {directory}", file=sys.stderr)
        return 1
    if not cos_credentials_configured():
        print("COS credentials are not configured", file=sys.stderr)
        return 1
    present = {path.name for path in directory.glob("*.mp4")}
    expected = {section.source for section in SECTIONS}
    missing = sorted(expected - present)
    if missing:
        print(f"Missing listed videos: {', '.join(missing)}", file=sys.stderr)
        return 1
    extras = sorted(present - expected)
    if extras:
        print(f"Unlisted, not uploaded: {', '.join(extras)}")
    if not _durations_match(directory):
        return 1
    for index, section in enumerate(SECTIONS):
        path = directory / section.source
        print(f"Lesson {index + 1}/{len(SECTIONS)} {section.source}", flush=True)
        hls_dir = Path("/tmp/mg-zgq-hls") / f"{section.lecture:02d}-{section.number:02d}"
        same_mp4 = content_length(head_object(section.object_key)) == path.stat().st_size
        ready = same_mp4 and verify_hls(section.object_key, read=get_object_bytes, head=head_object)
        job = argparse.Namespace(
            file=path,
            course_title=_COURSE_TITLE,
            lesson_title=section.title,
            course_id=_COURSE_ID,
            lesson_id=section.lesson_id,
            object_key=section.object_key,
            hls_dir=None if ready else hls_dir,
            sort_order=index,
        )
        if _publish_one(job) != 0:
            return 1
        if hls_dir.exists():
            shutil.rmtree(hls_dir)
    print(f"Processed {len(SECTIONS)} lessons; new lessons remain drafts until released")
    return 0


def _publish_one(args: argparse.Namespace) -> int:
    """Verify the complete catalog before writing media, then conditionally publish it."""
    if media_course_id(args.object_key) != args.course_id:
        print(f"Refusing object key outside the course directory: {args.object_key}", file=sys.stderr)
        return 1
    if not args.file.is_file():
        print(f"File not found: {args.file}", file=sys.stderr)
        return 1
    if not cos_credentials_configured():
        print("COS credentials are not configured", file=sys.stderr)
        return 1
    duration_ms = video_duration_ms(args.file)
    try:
        current_catalog, etag = _load_catalog()
    except (OSError, ValueError) as exc:
        print(f"Cannot load catalog: {exc}", file=sys.stderr)
        return 1
    catalog = _merge(current_catalog, args, duration_ms)
    payload = json.dumps(catalog, ensure_ascii=False).encode("utf-8")
    if parse_shared_catalog(payload) != catalog:
        print("Invalid or conflicting catalog entry; no files uploaded", file=sys.stderr)
        return 1
    size = args.file.stat().st_size
    current = head_object(args.object_key)
    remote_size = 0
    if current is not None:
        remote_size = int(current.get("Content-Length", current.get("ContentLength", 0)) or 0)
    already = remote_size == size
    if already:
        print(f"Already on COS key={args.object_key} bytes={size}")
    elif not upload_file(args.file, args.object_key, content_type="video/mp4", log_prefix="[TrainingCenter]"):
        print(f"Upload failed key={args.object_key}", file=sys.stderr)
        return 1
    else:
        print(f"Uploaded key={args.object_key} bytes={size} duration_ms={duration_ms}")
    if args.hls_dir is not None and not pack_hls(args.file, args.hls_dir):
        return 1
    if args.hls_dir is not None and not upload_hls(args.hls_dir, args.object_key):
        return 1
    if not upload_bytes(
        payload,
        CATALOG_OBJECT_KEY,
        content_type="application/json",
        log_prefix="[TrainingCenter]",
        forbid_overwrite=not etag,
        if_match=etag,
    ):
        print("Catalog upload failed", file=sys.stderr)
        return 1
    print(f"Catalog {CATALOG_OBJECT_KEY} lesson={args.lesson_title} duration_ms={duration_ms}")
    return 0


def main() -> int:
    """Upload one lesson, or every listed ZGQ cut in that folder."""
    _ = project_root
    args = _parse_args()
    if args.release_lesson:
        return _release(args.course_id, args.release_lesson)
    if args.zgq_dir is not None:
        return _publish_zgq(args.zgq_dir)
    return _publish_one(args)


if __name__ == "__main__":
    raise SystemExit(main())
