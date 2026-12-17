"""Frozen papers, family draws, and certificate numbers."""

from __future__ import annotations

import random

import pytest

from services.features.certification.bank_seed import seed_questions
from services.features.certification.draw import (
    BankItem,
    PaperSlot,
    PoolTooSmall,
    SlotSpec,
    blueprint_block,
    draw_paper,
    max_pairwise_shared,
)
from services.features.certification.numbers import make_certificate_number, parse_certificate_number
from services.features.certification.paper import freeze_paper, public_paper, score_paper
from services.features.certification.validate import clean_question, text_allows_shuffle


def _items() -> list[BankItem]:
    rows = []
    for row in seed_questions():
        rows.append(
            BankItem(
                question_id=row["id"],
                topic=row["topic"],
                family_key=row["family_key"],
                choice_ids=tuple(choice["id"] for choice in row["choices"]),
            )
        )
    return rows


def _slots() -> list[SlotSpec]:
    return [SlotSpec("theory", 3), SlotSpec("platform", 2)]


def _family_of(question_id: str) -> str:
    for row in seed_questions():
        if row["id"] == question_id:
            return str(row["family_key"])
    raise AssertionError(question_id)


def test_seed_bank_meets_the_draw() -> None:
    """The independent local bank can still feed a legacy 3+2 blueprint."""
    assert blueprint_block(_items(), _slots()) is None


def test_seed_keys_match_choices() -> None:
    """Every stored correct id is one of that item's choices."""
    for row in seed_questions():
        ids = {choice["id"] for choice in row["choices"]}
        assert row["correct_choice_id"] in ids
        for choice in row["choices"]:
            assert text_allows_shuffle(choice["zh"])
            assert text_allows_shuffle(choice["en"])


def test_same_seed_is_the_same_paper() -> None:
    """Refreshing must not roll a new paper. The stored layout is this function."""
    items = _items()
    slots = _slots()
    first = draw_paper(items, slots, random.Random(7))
    second = draw_paper(items, slots, random.Random(7))
    assert first == second


def test_two_people_do_not_share_one_paper() -> None:
    """Different rng streams draw different question sets, one item per family."""
    items = _items()
    slots = _slots()
    left = draw_paper(items, slots, random.Random(1))
    right = draw_paper(items, slots, random.Random(2))
    left_ids = [slot.question_id for slot in left]
    right_ids = [slot.question_id for slot in right]
    assert left_ids != right_ids
    assert len({_family_of(question_id) for question_id in left_ids}) == len(left_ids)
    assert len(left_ids) == 5


def test_small_bank_is_refused() -> None:
    """Fewer than three items per draw, or one family, cannot open a sitting."""
    thin = [
        BankItem("q1", "theory", "only", ("a", "b")),
        BankItem("q2", "theory", "only", ("a", "b")),
        BankItem("q3", "platform", "other", ("a", "b")),
        BankItem("q4", "platform", "other", ("a", "b")),
        BankItem("q5", "platform", "other", ("a", "b")),
    ]
    slots = [SlotSpec("theory", 1), SlotSpec("platform", 1)]
    assert blueprint_block(thin, slots) == "theory"


@pytest.mark.parametrize("shared", ["a", "z"])
def test_shared_family_never_shortens_a_paper(shared: str) -> None:
    """A shared family must be left for the topic with no alternative, regardless of draw order."""
    items = [
        BankItem("t1", "theory", shared, ("a", "b")),
        BankItem("t2", "theory", "only-theory", ("a", "b")),
        BankItem("t3", "theory", "only-theory", ("a", "b")),
        *(BankItem(f"p{i}", "platform", shared, ("a", "b")) for i in range(3)),
    ]
    slots = [SlotSpec("theory", 1), SlotSpec("platform", 1)]
    assert blueprint_block(items, slots) is None
    for seed in range(10):
        ids = {row.question_id for row in draw_paper(items, slots, random.Random(seed))}
        assert len(ids) == 2 and "t1" not in ids
    impossible = [items[0]] * 3 + items[3:]
    assert blueprint_block(impossible, slots) == "platform"
    with pytest.raises(PoolTooSmall):
        draw_paper(impossible, slots, random.Random(1))


def test_public_paper_hides_the_key_and_score_uses_ids() -> None:
    """A neighbor shouting the first option does not match a shuffled key."""
    question = {
        "stem": {"zh": "题干", "en": "Stem"},
        "choices": [
            {"id": "right", "zh": "对", "en": "Right"},
            {"id": "wrong", "zh": "错", "en": "Wrong"},
        ],
        "correct_choice_id": "right",
    }
    frozen = freeze_paper({"q": question}, [PaperSlot("q", ("wrong", "right"))])
    shown = public_paper(frozen, "zh")
    assert "correct_choice_id" not in shown[0]
    wrong, right = shown[0]["choices"]
    assert [wrong["text"], right["text"]] == ["错", "对"]
    assert score_paper(frozen, {"q": "right"}, 80) == (0, False)
    assert score_paper(frozen, {"q": wrong["id"]}, 80) == (0, False)
    assert score_paper(frozen, {"q": right["id"]}, 80) == (100, True)
    assert public_paper(frozen, "en")[0]["choices"][1]["id"] == right["id"]


def test_letter_position_wording_is_rejected() -> None:
    """Shuffle cannot keep "all of the above" or "以上都是"."""
    assert text_allows_shuffle("双气泡图")
    assert not text_allows_shuffle("以上都是")
    payload = {
        "topic": "theory",
        "family_key": "compare",
        "stem_zh": "用哪一种图？",
        "stem_en": "Which map?",
        "correct_index": 0,
        "choices": [
            {"zh": "双气泡图", "en": "Double bubble"},
            {"zh": "以上都是", "en": "All of the above"},
        ],
    }
    assert clean_question(payload) is None


def test_certificate_number_check_character() -> None:
    """A mistyped number does not reach the database."""
    number = make_certificate_number()
    assert parse_certificate_number(number) == number
    assert parse_certificate_number(number.lower()) == number
    broken = number[:-1] + ("0" if number[-1] != "0" else "1")
    assert parse_certificate_number(broken) is None


@pytest.mark.parametrize("prefix", ["MS", "MG-T", "MS-2026", "A1-B2-C3", "ABCDEFGH"])
def test_public_serial_round_trip(prefix: str) -> None:
    """Changing the issuing prefix cannot invalidate a previously issued number."""
    number = make_certificate_number(prefix)
    assert number.startswith(prefix + "-") and len(number) == len(prefix) + 16
    assert [len(group) for group in number.rsplit("-", 3)[1:]] == [4, 4, 5]
    assert parse_certificate_number(number.lower()) == number
    assert parse_certificate_number(f"{prefix}-0000-DEMO-00000") is None
    assert parse_certificate_number(f"{prefix}-DEMO-00000") is None
    assert parse_certificate_number(f"{prefix}-0000-00000") == f"{prefix}-0000-00000"


def test_compact_and_ambiguous_serial_numbers() -> None:
    """Year-like prefix components must not be mistaken for the extra random group."""
    assert parse_certificate_number("MGT000000000") == "MG-T-0000-00000"
    assert parse_certificate_number("0000-00000") == "MG-T-0000-00000"
    assert parse_certificate_number("MGT0000000000000") == "MG-T-0000-0000-00000"
    assert parse_certificate_number("MS-2026-0000-00000") == "MS-2026-0000-00000"
    assert parse_certificate_number("MS-2026-0000-0000A") == "MS-2026-0000-0000A"
    assert parse_certificate_number("MS-2026-0000-00001") is None
    assert parse_certificate_number("MS-2026-0000-0000-00000") == "MS-2026-0000-0000-00000"


def test_overlap_counts_shared_ids() -> None:
    """The author sample reports the worst pair, not the papers."""
    assert max_pairwise_shared([["a", "b"], ["b", "c"], ["a", "b"]]) == 2


def test_draw_of_one_from_a_thin_family_raises() -> None:
    """draw_paper refuses when the readiness check fails."""
    items = [BankItem("q1", "theory", "only", ("a", "b"))]
    with pytest.raises(PoolTooSmall):
        draw_paper(items, [SlotSpec("theory", 1)], random.Random(1))
