"""One question at a time, no rewind, and a missed lease cannot pass."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from services.features.certification.sitting import (
    BadChoice,
    Sitting,
    open_view,
    reduce_sitting,
    should_issue,
)


def _paper() -> list[dict]:
    return [
        {
            "question_id": "q1",
            "stem": {"zh": "一", "en": "one"},
            "choices": [
                {"id": "a", "zh": "甲", "en": "A"},
                {"id": "b", "zh": "乙", "en": "B"},
            ],
            "correct_choice_id": "a",
        },
        {
            "question_id": "q2",
            "stem": {"zh": "二", "en": "two"},
            "choices": [
                {"id": "c", "zh": "丙", "en": "C"},
                {"id": "d", "zh": "丁", "en": "D"},
            ],
            "correct_choice_id": "d",
        },
    ]


def _sitting(now: datetime) -> Sitting:
    return Sitting(
        cursor=0,
        answers={},
        paper=_paper(),
        pass_percent=80,
        expires_at=now + timedelta(minutes=10),
        seen_at=now,
        started_at=now,
        status="open",
    )


def test_candidate_sees_only_the_current_question() -> None:
    """Later stems and the answer key stay off the payload."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    sitting = _sitting(now)
    view = open_view(sitting.paper, sitting.cursor, sitting.answers, "zh")
    blob = json.dumps(view)
    assert view["question"]["id"] == "q1"
    assert "q2" not in blob
    assert "correct_choice_id" not in blob


def test_next_moves_forward_and_the_last_one_scores() -> None:
    """Next never returns to an earlier question. The last next closes the paper."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    sitting = _sitting(now)
    first = reduce_sitting(sitting, now, "next", "a")
    assert first.status == "open"
    assert first.cursor == 1
    assert first.cursor > sitting.cursor
    view = open_view(first.paper, first.cursor, first.answers, "en")
    assert view["question"]["id"] == "q2"
    assert "q1" not in json.dumps(view["question"])
    done = reduce_sitting(first, now, "next", "d")
    assert done.status == "submitted"
    assert done.passed is True
    assert done.score_percent == 100
    assert should_issue(done) is True


def test_a_wrong_last_answer_does_not_pass() -> None:
    """The bar is the stored percent, not the fact that every question was visited."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    first = reduce_sitting(_sitting(now), now, "next", "a")
    done = reduce_sitting(first, now, "next", "c")
    assert done.status == "submitted"
    assert done.passed is False
    assert done.score_percent == 50
    assert should_issue(done) is False


def test_a_missed_lease_fails_even_with_a_perfect_paper() -> None:
    """Closing the browser is a fail. Saved answers are kept and still cannot pass."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    sitting = replace(
        _sitting(now),
        answers={"q1": "a", "q2": "d"},
        seen_at=now - timedelta(seconds=21),
    )
    closed = reduce_sitting(sitting, now, "touch", "a")
    assert closed.status == "abandoned"
    assert closed.passed is False
    assert closed.score_percent == 100
    assert closed.cursor == 0
    assert should_issue(closed) is False


def test_a_late_answer_is_not_stored_after_the_lease() -> None:
    """The choice on a request that already missed the lease does not count."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    sitting = replace(_sitting(now), seen_at=now - timedelta(seconds=21))
    closed = reduce_sitting(sitting, now, "next", "a")
    assert closed.status == "abandoned"
    assert closed.answers == {}
    assert closed.cursor == 0


def test_heartbeat_saves_the_current_choice_without_advancing() -> None:
    """A refresh within the lease resumes the same question, with the choice kept."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    moved = reduce_sitting(_sitting(now), now, "touch", "b")
    assert moved.status == "open"
    assert moved.cursor == 0
    assert moved.answers == {"q1": "b"}
    assert moved.seen_at == now
    view = open_view(moved.paper, moved.cursor, moved.answers, "zh")
    assert view["selected"] == "b"
    assert view["question"]["id"] == "q1"


def test_a_choice_from_another_question_does_not_move_the_cursor() -> None:
    """Heartbeat ignores a choice that is not on the question currently shown."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    kept = reduce_sitting(_sitting(now), now, "touch", "d")
    assert kept.status == "open"
    assert kept.cursor == 0
    assert kept.answers == {}
    assert kept.seen_at == now


def test_next_rejects_a_missing_or_unknown_choice() -> None:
    """Next requires one of the choices on this question."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    sitting = _sitting(now)
    with pytest.raises(BadChoice):
        reduce_sitting(sitting, now, "next", None)
    with pytest.raises(BadChoice):
        reduce_sitting(sitting, now, "next", "nope")


def test_clock_expiry_scores_saved_answers_and_can_pass() -> None:
    """Time running out is not the same as leaving. A finished paper can still pass."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    sitting = replace(
        _sitting(now),
        answers={"q1": "a", "q2": "d"},
        expires_at=now - timedelta(seconds=1),
    )
    closed = reduce_sitting(sitting, now, "check", None)
    assert closed.status == "expired"
    assert closed.passed is True
    assert should_issue(closed) is True


@pytest.mark.parametrize(("last_seen", "ended"), [(21, "abandoned"), (20, "expired")])
def test_late_sweep_uses_first_deadline(last_seen: int, ended: str) -> None:
    """A delayed catalog check cannot turn a previously abandoned sitting into a pass."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    sitting = _sitting(now)
    sitting.answers = {"q1": "a", "q2": "d"}
    sitting.seen_at = sitting.expires_at - timedelta(seconds=last_seen)
    closed = reduce_sitting(sitting, sitting.expires_at + timedelta(hours=1), "check", None)
    assert closed.status == ended
    assert closed.score_percent == 100
    assert should_issue(closed) == (ended == "expired")


def test_a_catalog_check_does_not_extend_the_lease() -> None:
    """Listing exams must not count as a heartbeat."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    seen = now - timedelta(seconds=10)
    sitting = replace(_sitting(now), seen_at=seen)
    same = reduce_sitting(sitting, now, "check", None)
    assert same.status == "open"
    assert same.seen_at == seen
    refreshed = reduce_sitting(sitting, now, "touch", None)
    assert refreshed.status == "open"
    assert refreshed.seen_at == now
    assert refreshed.cursor == 0


def test_a_closed_sitting_does_not_move_again() -> None:
    """A second next after the paper is closed does not rewrite the result."""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    first = reduce_sitting(_sitting(now), now, "next", "a")
    done = reduce_sitting(first, now, "next", "d")
    again = reduce_sitting(done, now + timedelta(seconds=5), "next", "c")
    assert again.status == "submitted"
    assert again.cursor == done.cursor
    assert again.score_percent == 100
    assert again.passed is True
