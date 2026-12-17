#!/usr/bin/env python3
"""Verify shared lesson quizzes, or publish new private banks without overwriting.

Default: read back all 30 ZGQ quizzes. Supply --course-id for another shared
course, --import-dir for reviewed <lesson-id>.json files, and --publish only
after checking the local banks against the current transcripts.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:
    from _path_setup import project_root
except ModuleNotFoundError:
    from scripts.db._path_setup import project_root

from services.features.training_center.quiz_bank import MAX_QUIZ_BYTES, QuizBank, quiz_key
from services.features.training_center.shared_catalog import SharedLesson, load_shared_catalog
from services.features.training_center.transcript import load_transcript
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS
from services.utils.tencent_cos_client import get_object_bytes, head_object, upload_bytes


def _remote(key: str) -> bytes:
    raw = get_object_bytes(key, max_bytes=MAX_QUIZ_BYTES + 1, raise_on_error=True)
    if not raw or len(raw) > MAX_QUIZ_BYTES:
        raise ValueError("Missing or oversized quiz")
    return raw


def _validate(lesson: SharedLesson, folder: Path | None) -> QuizBank:
    key = quiz_key(lesson["object_key"])
    transcript = load_transcript(lesson["object_key"], lesson["duration_ms"])
    if not transcript:
        raise ValueError(f"Missing transcript: {lesson['id']}")
    raw = (folder / f"{lesson['id']}.json").read_bytes() if folder else _remote(key)
    if len(raw) > MAX_QUIZ_BYTES:
        raise ValueError("Oversized quiz")
    bank = QuizBank.model_validate_json(raw)
    bank.check_source(lesson["id"], transcript)
    if folder and head_object(key) and QuizBank.model_validate_json(_remote(key)) != bank:
        raise ValueError(f"Refusing to replace existing quiz: {lesson['id']}")
    return bank


def _publish(lesson: SharedLesson, bank: QuizBank) -> None:
    key = quiz_key(lesson["object_key"])
    if not head_object(key):
        raw = bank.model_dump_json().encode()
        if len(raw) > MAX_QUIZ_BYTES or not upload_bytes(
            raw, key, content_type="application/json", acl="private", forbid_overwrite=True, log_prefix="[LessonQuiz]"
        ):
            raise OSError(f"Cannot publish {lesson['id']}")
    if QuizBank.model_validate_json(_remote(key)) != bank:
        raise ValueError(f"Quiz read-back mismatch: {lesson['id']}")


def main() -> int:
    """Preflight the entire course before any writes, then check every saved bank."""
    _ = project_root
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--course-id", default=COURSE_ID)
    parser.add_argument("--import-dir", type=Path)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if args.publish and not args.import_dir:
        parser.error("--publish requires --import-dir")
    course = next((row for row in load_shared_catalog()["courses"] if row["id"] == args.course_id), None)
    if not course or not course["lessons"]:
        parser.error("No shared lessons found")
    lessons = course["lessons"]
    if args.course_id == COURSE_ID and {row["id"] for row in lessons} != {s.lesson_id for s in SECTIONS}:
        parser.error("Expected the full ZGQ syllabus")
    with ThreadPoolExecutor(max_workers=4) as pool:
        banks = list(pool.map(_validate, lessons, [args.import_dir] * len(lessons)))
        stems = [q.stem for bank in banks for q in bank.questions]
        if len(stems) != len(set(stems)):
            parser.error("Duplicate question across lessons")
        if args.publish:
            list(pool.map(_publish, lessons, banks))
    location = "COS" if args.publish or not args.import_dir else "local"
    print(f"Verified {len(banks)} {location} quizzes, {len(stems)} distinct questions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
