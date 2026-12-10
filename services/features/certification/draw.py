"""Per-candidate paper drawn from a question bank.

Moodle quizzes and Canvas question groups both pull N items from a bank and
shuffle them per attempt. Two gaps stay open in those products: a refresh can
be mistaken for a new draw if the layout is not stored, and the first person
to finish can read which items were wrong while others are still sitting.
This module only builds the frozen layout. Item review is withheld by the API.

A family is one idea written several ways. An attempt takes at most one item
from each family, so two paraphrases of the same question cannot both appear.
The bank for a slot must hold at least three times as many items as the draw,
and at least as many families as the draw. Canvas only warns when the draw
exceeds the bank; a sitting cannot open until this bar is met.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

MIN_POOL_FACTOR = 3
TOPICS = frozenset({"theory", "platform"})


class PoolTooSmall(Exception):
    """The bank cannot feed this blueprint without repeating a family."""

    def __init__(self, topic: str) -> None:
        self.topic = topic
        super().__init__(topic)


@dataclass(frozen=True)
class BankItem:
    """One active question the draw is allowed to see. No stem text."""

    question_id: str
    topic: str
    family_key: str
    choice_ids: tuple[str, ...]


@dataclass(frozen=True)
class SlotSpec:
    """One random slot: draw this many items from one topic."""

    topic: str
    count: int


@dataclass(frozen=True)
class PaperSlot:
    """A question chosen for one attempt, with the choice order to store."""

    question_id: str
    choice_order: tuple[str, ...]


def _eligible(items: list[BankItem], topic: str, used_families: set[str]) -> list[BankItem]:
    return [item for item in items if item.topic == topic and item.family_key not in used_families]


def blueprint_block(items: list[BankItem], slots: list[SlotSpec]) -> str | None:
    """Topic that cannot be drawn, or None when every slot can be filled."""
    used: set[str] = set()
    for slot in slots:
        eligible = _eligible(items, slot.topic, used)
        families = {item.family_key for item in eligible}
        if len(eligible) < slot.count * MIN_POOL_FACTOR or len(families) < slot.count:
            return slot.topic
        for family in sorted(families)[: slot.count]:
            used.add(family)
    return None


def draw_paper(items: list[BankItem], slots: list[SlotSpec], rng: random.Random) -> list[PaperSlot]:
    """Freeze one paper. The same rng sequence always yields the same paper."""
    blocked = blueprint_block(items, slots)
    if blocked is not None:
        raise PoolTooSmall(blocked)
    used: set[str] = set()
    picked: list[BankItem] = []
    for slot in slots:
        grouped: dict[str, list[BankItem]] = {}
        for item in _eligible(items, slot.topic, used):
            grouped.setdefault(item.family_key, []).append(item)
        families = list(grouped)
        rng.shuffle(families)
        chosen = families[: slot.count]
        for family in chosen:
            bucket = list(grouped[family])
            rng.shuffle(bucket)
            picked.append(bucket[0])
            used.add(family)
    rng.shuffle(picked)
    paper: list[PaperSlot] = []
    for item in picked:
        order = list(item.choice_ids)
        rng.shuffle(order)
        paper.append(PaperSlot(question_id=item.question_id, choice_order=tuple(order)))
    return paper


def max_pairwise_shared(papers: list[list[str]]) -> int:
    """Largest number of question ids shared by any two papers in the sample."""
    worst = 0
    for index, left in enumerate(papers):
        left_ids = set(left)
        for right in papers[index + 1 :]:
            worst = max(worst, len(left_ids & set(right)))
    return worst
