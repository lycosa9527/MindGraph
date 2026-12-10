"""Sequential sitting. The server keeps the cursor and only one question is visible."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any, Literal

from services.features.certification.paper import public_paper, score_paper

LEASE_SECONDS = 20
Action = Literal["touch", "next", "check"]


class BadChoice(Exception):
    """The choice is not one of the choices on the current question."""


@dataclass
class Sitting:
    """Mutable-looking state. Reducers return a new value and do not edit the old one."""

    cursor: int
    answers: dict[str, str]
    paper: list[dict[str, Any]]
    pass_percent: int
    expires_at: datetime
    seen_at: datetime | None
    started_at: datetime
    status: str
    score_percent: int | None = None
    passed: bool | None = None
    submitted_at: datetime | None = None


def seen_mark(sitting: Sitting) -> datetime:
    """Last proof the browser was still on the question. A missing mark uses the start."""
    if sitting.seen_at is not None:
        return sitting.seen_at
    return sitting.started_at


def close_reason(now: datetime, expires_at: datetime, seen_at: datetime) -> str | None:
    """Clock first, then the lease. A missed lease fails even when the answers would pass."""
    if now > expires_at:
        return "expired"
    if now - seen_at > timedelta(seconds=LEASE_SECONDS):
        return "abandoned"
    return None


def store_choice(
    paper: list[dict[str, Any]],
    cursor: int,
    answers: dict[str, str],
    choice_id: str,
) -> dict[str, str]:
    """Save the choice for the current question only. Later questions stay untouched."""
    if cursor < 0 or cursor >= len(paper):
        raise BadChoice
    row = paper[cursor]
    allowed = {str(choice["id"]) for choice in row.get("choices") or [] if isinstance(choice, dict)}
    if choice_id not in allowed:
        raise BadChoice
    updated = dict(answers)
    updated[str(row["question_id"])] = choice_id
    return updated


def finish(sitting: Sitting, reason: str, now: datetime) -> Sitting:
    """Score what was saved. Leaving the page cannot earn a certificate."""
    percent, passed = score_paper(sitting.paper, sitting.answers, sitting.pass_percent)
    if reason == "abandoned":
        passed = False
    status = "submitted"
    if reason == "abandoned":
        status = "abandoned"
    elif reason == "expired":
        status = "expired"
    return replace(
        sitting,
        status=status,
        score_percent=percent,
        passed=passed,
        submitted_at=now,
    )


def should_issue(sitting: Sitting) -> bool:
    """A certificate follows a real pass. An abandoned sitting never qualifies."""
    return sitting.status != "open" and sitting.passed is True


def visible_question(paper: list[dict[str, Any]], cursor: int, locale: str) -> dict[str, Any]:
    """The one question this cursor may show. The key stays off the payload."""
    return public_paper([paper[cursor]], locale)[0]


def open_view(
    paper: list[dict[str, Any]],
    cursor: int,
    answers: dict[str, str],
    locale: str,
) -> dict[str, Any]:
    """Candidate view of the current question, plus a saved choice when it still fits."""
    question = visible_question(paper, cursor, locale)
    selected = answers.get(str(question["id"]))
    allowed = {str(choice["id"]) for choice in question["choices"]}
    if selected not in allowed:
        selected = None
    return {"question": question, "selected": selected}


def reduce_sitting(
    sitting: Sitting,
    now: datetime,
    action: Action,
    choice_id: str | None,
) -> Sitting:
    """Advance, refresh the lease, or close. The cursor never moves backward."""
    if sitting.status != "open":
        return sitting
    reason = close_reason(now, sitting.expires_at, seen_mark(sitting))
    if reason is not None:
        return finish(sitting, reason, now)
    if sitting.cursor < 0 or sitting.cursor >= len(sitting.paper):
        return finish(sitting, "submitted", now)
    if action == "check":
        return sitting
    if action == "touch":
        answers = sitting.answers
        if choice_id:
            try:
                answers = store_choice(sitting.paper, sitting.cursor, answers, choice_id)
            except BadChoice:
                answers = sitting.answers
        return replace(sitting, answers=answers, seen_at=now)
    if action == "next":
        if not choice_id:
            raise BadChoice
        answers = store_choice(sitting.paper, sitting.cursor, sitting.answers, choice_id)
        nxt = replace(sitting, answers=answers, cursor=sitting.cursor + 1, seen_at=now)
        if nxt.cursor >= len(sitting.paper):
            return finish(nxt, "submitted", now)
        return nxt
    raise ValueError(action)
