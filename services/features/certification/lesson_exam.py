"""The MindSchool certificate paper draws from the shared course's private quiz banks."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from threading import Lock
from time import monotonic
from typing import Any
from uuid import UUID, uuid5

from services.features.certification.bank_seed import LESSON_SLOT
from services.features.certification.draw import BankItem, blueprint_block
from services.features.certification.errors import CertError
from services.features.training_center.quiz_bank import QUESTION_COUNT, QuizBank, load_quiz
from services.features.training_center.shared_catalog import load_shared_catalog
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS

_LESSONS = tuple(section.lesson_id for section in SECTIONS)
_POOL_LOCK = Lock()
type _Source = tuple[str, str, int]
type Bank = tuple[list[BankItem], dict[str, dict[str, Any]]]


def _sources() -> tuple[_Source, ...]:
    """A draft or missing lesson must not silently reduce the published pool."""
    course = next((row for row in load_shared_catalog()["courses"] if row["id"] == COURSE_ID), None)
    if not course or course.get("status", "published") != "published":
        raise ValueError("Course unavailable")
    rows = {row["id"]: row for row in course["lessons"] if row.get("status", "published") == "published"}
    if not set(_LESSONS).issubset(rows):
        raise ValueError("Incomplete course")
    return tuple((key, rows[key]["object_key"], rows[key]["duration_ms"]) for key in _LESSONS)


def _read(source: _Source) -> QuizBank:
    return load_quiz(*source)


@lru_cache(maxsize=1)
def _pool(sources: tuple[_Source, ...], _window: int) -> Bank:
    """Cache only the source pool. Every sitting draws and shuffles independently."""
    items: list[BankItem] = []
    by_id: dict[str, dict[str, Any]] = {}
    stems: set[str] = set()
    with ThreadPoolExecutor(max_workers=6) as workers:
        for bank in workers.map(_read, sources):
            namespace = UUID(bank.lesson_id)
            for question in bank.questions:
                stem = "".join(question.stem.split()).casefold()
                if stem in stems:
                    raise ValueError("Duplicate question in lesson banks")
                stems.add(stem)
                key = str(uuid5(namespace, stem))
                choices = [{"id": str(i), "zh": text} for i, text in enumerate(question.choices)]
                items.append(BankItem(key, LESSON_SLOT.topic, key, tuple(choice["id"] for choice in choices)))
                by_id[key] = {
                    "stem": {"zh": question.stem},
                    "choices": choices,
                    "correct_choice_id": str(question.correct),
                }
    return items, by_id


def _load() -> Bank:
    # Coalesce concurrent cold starts without holding a database connection.
    with _POOL_LOCK:
        return _pool(_sources(), int(monotonic() // 300))


async def load_lesson_bank() -> Bank:
    """Never fall back to the unrelated local question library on a COS failure."""
    try:
        return await asyncio.to_thread(_load)
    except (OSError, ValueError) as exc:
        raise CertError("lesson_bank_unavailable") from exc


async def lesson_exam_card(*, validate_bank: bool = False) -> dict[str, Any]:
    """Management checks the draw pool; learner page entry only checks publication."""
    try:
        if validate_bank:
            items, _ = await load_lesson_bank()
            ready = blueprint_block(items, [LESSON_SLOT]) is None
        else:
            await asyncio.to_thread(_sources)
            ready = True
    except (CertError, OSError, ValueError):
        ready = False
    return {
        "lesson_count": len(_LESSONS),
        "pool_size": len(_LESSONS) * QUESTION_COUNT,
        "question_count": LESSON_SLOT.count,
        "ready": ready,
    }
