"""Local, bounded lexical ranking of teaching materials for MindAgent citations."""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

_HAN = r"\u3400-\u4dbf\u4e00-\u9fff"
_WORDS = re.compile(rf"[{_HAN}]+|[^\W_{_HAN}]+")
_FILLERS = re.compile(r"请问|请帮我|如何|为什么|什么|怎么|哪些|介绍|解释|有关|关于|[的了是与在吗请]")
_STOP_WORDS = frozenset(
    "a an and are as at be by can do does explain for from give how i in is it me of on or please "
    "show tell that the this to was what when where which who why with would you".split()
)
_MAX_TERMS = 12
EXCERPT_CHARS = 480
_OVERLAP = 120
_MAX_RESULTS = 5


def search_terms(query: str) -> tuple[str, ...]:
    """Use whole words and overlapping Han bigrams without requiring a dictionary."""
    terms: dict[str, None] = {}
    text = query[:1000].strip().lower()
    for word in _WORDS.findall(_FILLERS.sub(" ", text) if len(text) > 2 else text):
        if word in _STOP_WORDS:
            continue
        if "\u3400" <= word[0] <= "\u9fff":
            for index in range(max(1, len(word) - 1)):
                terms[word[index : index + 2]] = None
        elif len(word) <= 64:
            # Match the same regular plurals in the SQL shortlist and the passage scorer.
            term = word[:-1] if re.fullmatch(r"[a-z]{2,}[^siu]s", word) else word
            terms[term] = None
        if len(terms) >= _MAX_TERMS:
            break
    return tuple(terms)[:_MAX_TERMS]


@dataclass(frozen=True)
class Passage:
    """A citation refers to the original stored text, with one-based inclusive offsets."""

    score: int
    title: str
    start: int
    text: str

    def label(self, number: int) -> str:
        """Keep the original source offsets independent of the excerpt's formatting."""
        title = " ".join(self.title.split())
        return f"[{number}] {title} (chars {self.start + 1}-{self.start + len(self.text)})"


def _score(text: str, terms: tuple[str, ...], phrase: str) -> int:
    """Prefer coverage and contiguous phrases to repetitions of a single keyword."""
    lowered = text.lower()
    words = Counter(_WORDS.findall(lowered)) if any(term.isascii() for term in terms) else Counter()
    counts = [words[term] + words[term + "s"] if term.isascii() else lowered.count(term) for term in terms]
    coverage = sum(count > 0 for count in counts)
    if not coverage:
        return 0
    repetitions = sum(min(2, count) for count in counts)
    return 5 * coverage + repetitions + (8 if phrase and phrase in lowered else 0)


def rank_passages(materials: Iterable[tuple[str, str]], terms: tuple[str, ...], query: str) -> list[Passage]:
    """Keep the best window per document, deduplicate excerpts, then number without gaps."""
    phrase = query.strip().lower()[:120]
    candidates: list[Passage] = []
    for title, content in materials:
        title_score = _score(title, terms, phrase)
        best: Passage | None = None
        for start in range(0, len(content), EXCERPT_CHARS - _OVERLAP):
            text = content[start : start + EXCERPT_CHARS]
            body_score = _score(text, terms, phrase)
            score = body_score + title_score
            if not body_score and len(content) > EXCERPT_CHARS:
                continue
            if score and (best is None or score > best.score):
                best = Passage(score, title, start, text)
            if start + EXCERPT_CHARS >= len(content):
                break
        if best:
            candidates.append(best)

    seen: set[str] = set()
    results: list[Passage] = []
    for passage in sorted(candidates, key=lambda item: item.score, reverse=True):
        key = " ".join(passage.text.casefold().split())
        if key not in seen:
            seen.add(key)
            results.append(passage)
            if len(results) == _MAX_RESULTS:
                break
    return results
