"""Inline markdown spans for MindMate reply documents, including math."""

from __future__ import annotations

import re
from dataclasses import dataclass

from services.mindmate.reply_markdown_latex import LatexReader, linearize_latex

_LINK_RE = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_IMAGE_RE = re.compile(r"!\[([^\]\n]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_AUTOLINK_RE = re.compile(r"<((?:https?://|mailto:)[^>\s]+)>", re.IGNORECASE)
_BARE_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>]+", re.IGNORECASE)
_ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")
_URL_TRAIL = ".,;:!?)]}\"'"


@dataclass(frozen=True)
class InlineSpan:
    """One styled slice of a markdown line."""

    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    math: bool = False
    strike: bool = False
    link: str = ""
    image: str = ""


@dataclass(frozen=True)
class _Token:
    spans: tuple[InlineSpan, ...]
    next_index: int


def clean_docx_text(text: str) -> str:
    """Drop control characters that Word rejects inside a run."""
    return _ILLEGAL_XML_RE.sub("", text)


def inline_plain_text(text: str) -> str:
    """Visible text of one markdown line, without markers or math delimiters."""
    return "".join(span.text for span in parse_inline(text))


def parse_inline(text: str, *, bold: bool = False, italic: bool = False) -> list[InlineSpan]:
    """Split one markdown line into styled spans, including `$...$` math."""
    spans: list[InlineSpan] = []
    buffer: list[str] = []
    index = 0
    while index < len(text):
        token = _try_token(text, index, bold=bold, italic=italic)
        if token is None:
            buffer.append(text[index])
            index += 1
            continue
        _flush(spans, buffer, bold=bold, italic=italic)
        spans.extend(token.spans)
        index = token.next_index
    _flush(spans, buffer, bold=bold, italic=italic)
    return _merge(spans)


def _flush(spans: list[InlineSpan], buffer: list[str], *, bold: bool, italic: bool) -> None:
    if not buffer:
        return
    spans.append(InlineSpan("".join(buffer), bold=bold, italic=italic))
    buffer.clear()


def _merge(spans: list[InlineSpan]) -> list[InlineSpan]:
    merged: list[InlineSpan] = []
    for span in spans:
        if not span.text and not span.image:
            continue
        if merged and _same_style(merged[-1], span) and not span.image:
            previous = merged[-1]
            merged[-1] = InlineSpan(
                previous.text + span.text,
                bold=previous.bold,
                italic=previous.italic,
                code=previous.code,
                math=previous.math,
                strike=previous.strike,
                link=previous.link,
                image=previous.image,
            )
            continue
        merged.append(span)
    return merged


def _same_style(left: InlineSpan, right: InlineSpan) -> bool:
    return (
        left.bold == right.bold
        and left.italic == right.italic
        and left.code == right.code
        and left.math == right.math
        and left.strike == right.strike
        and left.link == right.link
        and left.image == right.image
    )


def _try_token(text: str, index: int, *, bold: bool, italic: bool) -> _Token | None:
    math = _try_math(text, index, bold=bold, italic=italic)
    if math is not None:
        return math
    image = _try_image(text, index, bold=bold, italic=italic)
    if image is not None:
        return image
    emphasis = _try_emphasis(text, index, bold=bold, italic=italic)
    if emphasis is not None:
        return emphasis
    code = _try_code(text, index, bold=bold, italic=italic)
    if code is not None:
        return code
    strike = _try_strike(text, index, bold=bold, italic=italic)
    if strike is not None:
        return strike
    link = _try_link(text, index, bold=bold, italic=italic)
    if link is not None:
        return link
    autolink = _try_autolink(text, index, bold=bold, italic=italic)
    if autolink is not None:
        return autolink
    return _try_backslash(text, index, bold=bold, italic=italic)


def _span(text: str, *, bold: bool, italic: bool, code: bool = False, math: bool = False) -> InlineSpan:
    return InlineSpan(text, bold=bold, italic=italic, code=code, math=math)


def _try_math(text: str, index: int, *, bold: bool, italic: bool) -> _Token | None:
    display = _delimited(text, index, "$$", "$$")
    if display is not None:
        return _math_token(display[0], display[1], bold=bold, italic=italic)
    bracket = _delimited(text, index, r"\[", r"\]")
    if bracket is not None:
        return _math_token(bracket[0], bracket[1], bold=bold, italic=italic)
    inline_paren = _delimited(text, index, r"\(", r"\)")
    if inline_paren is not None:
        return _math_token(inline_paren[0], inline_paren[1], bold=bold, italic=italic)
    if text[index] != "$":
        return None
    if not _dollar_can_open(text, index):
        return None
    end = _closing_dollar(text, index + 1)
    if end is None:
        return None
    return _math_token(text[index + 1 : end], end + 1, bold=bold, italic=italic)


def _math_token(body: str, next_index: int, *, bold: bool, italic: bool) -> _Token | None:
    linear = linearize_latex(body)
    if not linear:
        return None
    return _Token((_span(linear, bold=bold, italic=italic, math=True),), next_index)


def _dollar_can_open(text: str, index: int) -> bool:
    if index > 0 and _is_ascii_word(text[index - 1]):
        return False
    if index + 1 >= len(text) or text[index + 1] in " $\t":
        return False
    return True


def _closing_dollar(text: str, start: int) -> int | None:
    end = text.find("$", start)
    while end != -1:
        preceded_by_space = text[end - 1] in " \t"
        followed_by_word = end + 1 < len(text) and _is_ascii_word(text[end + 1])
        if not preceded_by_space and not followed_by_word:
            return end
        end = text.find("$", end + 1)
    return None


def _is_ascii_word(char: str) -> bool:
    return char.isascii() and (char.isalnum() or char == "_")


def _delimited(text: str, index: int, opener: str, closer: str) -> tuple[str, int] | None:
    if not text.startswith(opener, index):
        return None
    end = text.find(closer, index + len(opener))
    if end == -1:
        return None
    return text[index + len(opener) : end], end + len(closer)


def _try_emphasis(text: str, index: int, *, bold: bool, italic: bool) -> _Token | None:
    for marker, make_bold, make_italic in (
        ("***", True, True),
        ("___", True, True),
        ("**", True, False),
        ("__", True, False),
    ):
        found = _delimited(text, index, marker, marker)
        if found is None or not found[0]:
            continue
        inner = parse_inline(found[0], bold=bold or make_bold, italic=italic or make_italic)
        return _Token(tuple(inner), found[1])
    if text.startswith("*", index) and not text.startswith("**", index):
        return _wrapped_emphasis(text, index, "*", bold=bold, italic=True)
    if text.startswith("_", index) and not text.startswith("__", index) and _underscore_opens(text, index):
        return _wrapped_emphasis(text, index, "_", bold=bold, italic=True)
    return None


def _wrapped_emphasis(
    text: str,
    index: int,
    marker: str,
    *,
    bold: bool,
    italic: bool,
) -> _Token | None:
    found = _delimited(text, index, marker, marker)
    if found is None or not found[0].strip():
        return None
    if marker == "_" and not _underscore_closes(text, found[1] - 1):
        return None
    inner = parse_inline(found[0], bold=bold, italic=italic)
    return _Token(tuple(inner), found[1])


def _underscore_opens(text: str, index: int) -> bool:
    if index > 0 and _is_ascii_word(text[index - 1]):
        return False
    return index + 1 < len(text) and not text[index + 1].isspace()


def _underscore_closes(text: str, close_index: int) -> bool:
    if close_index <= 0 or text[close_index - 1].isspace():
        return False
    return close_index + 1 >= len(text) or not _is_ascii_word(text[close_index + 1])


def _try_code(text: str, index: int, *, bold: bool, italic: bool) -> _Token | None:
    if text.startswith("``", index):
        found = _delimited(text, index, "``", "``")
        if found is not None:
            return _Token((_span(found[0], bold=bold, italic=italic, code=True),), found[1])
    found = _delimited(text, index, "`", "`")
    if found is None:
        return None
    return _Token((_span(found[0], bold=bold, italic=italic, code=True),), found[1])


def _try_strike(text: str, index: int, *, bold: bool, italic: bool) -> _Token | None:
    found = _delimited(text, index, "~~", "~~")
    if found is None or not found[0]:
        return None
    inner = parse_inline(found[0], bold=bold, italic=italic)
    struck = tuple(
        InlineSpan(
            span.text,
            bold=span.bold,
            italic=span.italic,
            code=span.code,
            math=span.math,
            strike=True,
            link=span.link,
            image=span.image,
        )
        for span in inner
    )
    return _Token(struck, found[1])


def _try_link(text: str, index: int, *, bold: bool, italic: bool) -> _Token | None:
    if text[index] != "[":
        return None
    match = _LINK_RE.match(text, index)
    if match is None:
        return None
    label = parse_inline(match.group(1), bold=bold, italic=italic)
    href = match.group(2).strip()
    linked = tuple(
        InlineSpan(
            span.text,
            bold=span.bold,
            italic=span.italic,
            code=span.code,
            math=span.math,
            strike=span.strike,
            link=href,
            image=span.image,
        )
        for span in label
    )
    return _Token(linked, match.end())


def _try_image(text: str, index: int, *, bold: bool, italic: bool) -> _Token | None:
    if text[index] != "!":
        return None
    match = _IMAGE_RE.match(text, index)
    if match is None:
        return None
    alt = match.group(1).strip()
    href = match.group(2).strip()
    label = alt if alt and not alt.lower().startswith("mg:") else ""
    span = InlineSpan(label, bold=bold, italic=italic, image=href)
    return _Token((span,), match.end())


def _try_autolink(text: str, index: int, *, bold: bool, italic: bool) -> _Token | None:
    angled = _AUTOLINK_RE.match(text, index)
    if angled is not None:
        href = angled.group(1)
        return _Token((InlineSpan(href, bold=bold, italic=italic, link=href),), angled.end())
    bare = _BARE_URL_RE.match(text, index)
    if bare is None:
        return None
    raw = bare.group(0)
    trimmed = raw.rstrip(_URL_TRAIL)
    if not trimmed:
        return None
    href = trimmed if "://" in trimmed else f"https://{trimmed}"
    return _Token(
        (InlineSpan(trimmed, bold=bold, italic=italic, link=href),),
        index + len(trimmed),
    )


def _try_backslash(text: str, index: int, *, bold: bool, italic: bool) -> _Token | None:
    if text[index] != "\\" or index + 1 >= len(text):
        return None
    nxt = text[index + 1]
    if nxt in "\\`*_{}[]()#+-.!|":
        return _Token((_span(nxt, bold=bold, italic=italic),), index + 2)
    if not nxt.isalpha():
        return None
    reader = LatexReader(text[index:])
    atom = reader.read_atom()
    if reader.index <= 1 or not atom.strip():
        return None
    return _Token((_span(atom, bold=bold, italic=italic, math=True),), index + reader.index)


__all__ = [
    "InlineSpan",
    "clean_docx_text",
    "inline_plain_text",
    "linearize_latex",
    "parse_inline",
]
