"""Freeze a drawn paper and score it without handing back the key."""

from __future__ import annotations

import secrets
from typing import Any

from services.features.certification.draw import PaperSlot
from services.features.training.courses.serialize import localized_text


def freeze_paper(questions_by_id: dict[str, dict[str, Any]], slots: list[PaperSlot]) -> list[dict[str, Any]]:
    """Store stems and choices in the order this candidate will see."""
    frozen: list[dict[str, Any]] = []
    for slot in slots:
        question = questions_by_id[slot.question_id]
        by_id = {str(choice["id"]): choice for choice in question["choices"]}
        # Bank IDs repeat across questions. A delayed save or double submit must
        # never be interpreted as an answer to the next question.
        ids = {key: secrets.token_hex(12) for key in slot.choice_order}
        frozen.append(
            {
                "question_id": slot.question_id,
                "stem": question["stem"],
                "choices": [{**by_id[key], "id": ids[key]} for key in slot.choice_order],
                "correct_choice_id": ids[question["correct_choice_id"]],
            }
        )
    return frozen


def public_paper(frozen: list[dict[str, Any]], locale: str) -> list[dict[str, Any]]:
    """Candidate view. The correct choice id is not part of this payload."""
    rows: list[dict[str, Any]] = []
    for row in frozen:
        rows.append(
            {
                "id": row["question_id"],
                "stem": localized_text(row.get("stem"), locale),
                "choices": [
                    {"id": str(choice["id"]), "text": localized_text(choice, locale)}
                    for choice in row.get("choices") or []
                ],
            }
        )
    return rows


def score_paper(frozen: list[dict[str, Any]], answers: dict[str, str], pass_percent: int) -> tuple[int, bool]:
    """Percent correct. A shouted letter never matches, because grading uses choice ids."""
    if not frozen:
        return 0, False
    correct = 0
    for row in frozen:
        allowed = {str(choice["id"]) for choice in row.get("choices") or []}
        given = answers.get(str(row["question_id"]))
        if given in allowed and given == row.get("correct_choice_id"):
            correct += 1
    percent = (100 * correct) // len(frozen)
    return percent, percent >= pass_percent
