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
from collections import Counter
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


def _family_draw(items: list[BankItem], slots: list[SlotSpec], rng: random.Random | None) -> list[list[BankItem]]:
    """Choose one bucket per question, preserving enough families for the other topic."""
    if not slots:
        raise PoolTooSmall("empty")
    used: set[str] = set()
    buckets: list[list[BankItem]] = []
    for index, slot in enumerate(slots):
        grouped: dict[str, list[BankItem]] = {}
        for item in items:
            if item.topic == slot.topic and item.family_key not in used:
                grouped.setdefault(item.family_key, []).append(item)
        if (
            slot.count < 1
            or len(grouped) < slot.count
            or sum(map(len, grouped.values())) < slot.count * MIN_POOL_FACTOR
        ):
            raise PoolTooSmall(slot.topic)
        families = list(grouped)
        if rng is not None:
            rng.shuffle(families)
        if index + 1 < len(slots):
            following = slots[index + 1]
            sizes = Counter(item.family_key for item in items if item.topic == following.topic)
            reserved = used.union(families[: slot.count])
            available = [size for key, size in sizes.items() if key not in reserved]
            if len(available) < following.count or sum(available) < following.count * MIN_POOL_FACTOR:
                # For the two-topic blueprint, consume the fewest shared variants possible.
                families.sort(key=sizes.__getitem__)
        for family in families[: slot.count]:
            buckets.append(grouped[family])
            used.add(family)
    return buckets


def blueprint_block(items: list[BankItem], slots: list[SlotSpec]) -> str | None:
    """Topic that cannot be drawn, or None when every slot can be filled."""
    try:
        _family_draw(items, slots, None)
    except PoolTooSmall as error:
        return error.topic
    return None


def draw_paper(items: list[BankItem], slots: list[SlotSpec], rng: random.Random) -> list[PaperSlot]:
    """Freeze one paper. The same rng sequence always yields the same paper."""
    picked = [rng.choice(bucket) for bucket in _family_draw(items, slots, rng)]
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
