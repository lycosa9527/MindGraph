"""Linearize LaTeX math snippets for MindMate Word export."""

from __future__ import annotations

_SUPER_MAP = {
    "0": "⁰",
    "1": "¹",
    "2": "²",
    "3": "³",
    "4": "⁴",
    "5": "⁵",
    "6": "⁶",
    "7": "⁷",
    "8": "⁸",
    "9": "⁹",
    "+": "⁺",
    "-": "⁻",
    "=": "⁼",
    "(": "⁽",
    ")": "⁾",
    "n": "ⁿ",
    "i": "ⁱ",
}
_SUB_MAP = {
    "0": "₀",
    "1": "₁",
    "2": "₂",
    "3": "₃",
    "4": "₄",
    "5": "₅",
    "6": "₆",
    "7": "₇",
    "8": "₈",
    "9": "₉",
    "+": "₊",
    "-": "₋",
    "=": "₌",
    "(": "₍",
    ")": "₎",
    "a": "ₐ",
    "e": "ₑ",
    "i": "ᵢ",
    "o": "ₒ",
    "r": "ᵣ",
    "u": "ᵤ",
    "x": "ₓ",
}
_COMMANDS = {
    "times": "×",
    "cdot": "·",
    "div": "÷",
    "pm": "±",
    "mp": "∓",
    "leq": "≤",
    "le": "≤",
    "geq": "≥",
    "ge": "≥",
    "neq": "≠",
    "ne": "≠",
    "approx": "≈",
    "equiv": "≡",
    "sim": "∼",
    "propto": "∝",
    "infty": "∞",
    "partial": "∂",
    "nabla": "∇",
    "forall": "∀",
    "exists": "∃",
    "in": "∈",
    "notin": "∉",
    "subset": "⊂",
    "subseteq": "⊆",
    "cup": "∪",
    "cap": "∩",
    "to": "→",
    "rightarrow": "→",
    "leftarrow": "←",
    "Rightarrow": "⇒",
    "Leftarrow": "⇐",
    "leftrightarrow": "↔",
    "ldots": "…",
    "cdots": "⋯",
    "dots": "…",
    "degree": "°",
    "circ": "∘",
    "angle": "∠",
    "triangle": "△",
    "perp": "⊥",
    "parallel": "∥",
    "int": "∫",
    "sum": "∑",
    "prod": "∏",
    "langle": "⟨",
    "rangle": "⟩",
    "pi": "π",
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "theta": "θ",
    "lambda": "λ",
    "mu": "μ",
    "sigma": "σ",
    "omega": "ω",
    "Delta": "Δ",
    "Omega": "Ω",
    "Sigma": "Σ",
    "Pi": "Π",
    "vert": "|",
    "lvert": "|",
    "rvert": "|",
    "mid": "|",
    "quad": " ",
    "qquad": "  ",
    "left": "",
    "right": "",
    "bigl": "",
    "bigr": "",
    "Bigl": "",
    "Bigr": "",
    "biggl": "",
    "biggr": "",
    "Biggl": "",
    "Biggr": "",
    "big": "",
    "Big": "",
    "bigg": "",
    "Bigg": "",
}
_TEXT_COMMANDS = frozenset({"text", "mathrm", "mathbf", "mathit", "textbf", "textit", "operatorname", "mbox"})
_FRAC_COMMANDS = frozenset({"frac", "dfrac", "tfrac", "cfrac"})
_ESCAPED_SYMBOLS = {
    "\\": "\\",
    "%": "%",
    "&": "&",
    "#": "#",
    "_": "_",
    "{": "{",
    "}": "}",
    "$": "$",
    ",": " ",
    ";": " ",
    ":": " ",
    "!": "",
    " ": " ",
}


class LatexReader:
    """Walk a LaTeX math snippet and emit readable text."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.index = 0

    def _eof(self) -> bool:
        return self.index >= len(self.source)

    def _peek(self) -> str:
        if self._eof():
            return ""
        return self.source[self.index]

    def _advance(self) -> str:
        char = self._peek()
        if char:
            self.index += 1
        return char

    def _skip_spaces(self) -> None:
        while not self._eof() and self._peek().isspace():
            self._advance()

    def read_sequence(self, *, stop: str = "") -> str:
        """Read atoms until `stop` or the end of the snippet."""
        parts: list[str] = []
        while not self._eof():
            if stop and self._peek() == stop:
                break
            parts.append(self.read_atom())
        return "".join(parts)

    def read_atom(self) -> str:
        """Read one math atom: group, script, command, or character."""
        if self._eof():
            return ""
        char = self._peek()
        if char.isspace():
            self._advance()
            while not self._eof() and self._peek().isspace():
                self._advance()
            return " "
        if char == "{":
            self._advance()
            body = self.read_sequence(stop="}")
            if self._peek() == "}":
                self._advance()
            return body
        if char == "}":
            self._advance()
            return ""
        if char in "^_":
            superscript = char == "^"
            self._advance()
            return _to_script(self._read_script_body(), superscript=superscript)
        if char == "\\":
            return self._read_command()
        self._advance()
        return char

    def _read_script_body(self) -> str:
        self._skip_spaces()
        if self._eof():
            return ""
        if self._peek() in "{\\":
            return self.read_atom()
        return self._advance()

    def _read_required_group(self) -> str:
        self._skip_spaces()
        return self.read_atom()

    def _read_command(self) -> str:
        self._advance()
        if self._eof():
            return ""
        char = self._peek()
        if not char.isalpha():
            self._advance()
            return _ESCAPED_SYMBOLS.get(char, char)
        start = self.index
        while not self._eof() and self._peek().isalpha():
            self._advance()
        name = self.source[start : self.index]
        if name in _FRAC_COMMANDS:
            return _format_frac(self._read_required_group(), self._read_required_group())
        if name == "sqrt":
            return self._read_sqrt()
        if name == "binom":
            upper = self._read_required_group().strip()
            lower = self._read_required_group().strip()
            return f"C({upper}, {lower})"
        if name == "placeholder":
            return self._read_placeholder()
        if name in _TEXT_COMMANDS:
            return self._read_required_group()
        mapped = _COMMANDS.get(name)
        if mapped is None:
            return name
        return mapped

    def _read_sqrt(self) -> str:
        degree = ""
        self._skip_spaces()
        if self._peek() == "[":
            self._advance()
            degree = self.read_sequence(stop="]").strip()
            if self._peek() == "]":
                self._advance()
        return _format_sqrt(self._read_required_group(), degree)

    def _read_placeholder(self) -> str:
        self._skip_spaces()
        if self._peek() != "{":
            return "□"
        inner = self.read_atom().strip()
        return inner or "□"


def linearize_latex(source: str) -> str:
    """Turn a LaTeX math snippet into readable plain text."""
    return LatexReader(source.strip()).read_sequence().strip()


def _to_script(text: str, *, superscript: bool) -> str:
    mapping = _SUPER_MAP if superscript else _SUB_MAP
    if text and all(char in mapping for char in text):
        return "".join(mapping[char] for char in text)
    marker = "^" if superscript else "_"
    if len(text) == 1:
        return f"{marker}{text}"
    return f"{marker}({text})"


def _is_simple_term(text: str) -> bool:
    body = text.strip()
    if not body or len(body) > 8:
        return False
    return all(char.isalnum() or char in "+-." for char in body)


def _format_frac(numerator: str, denominator: str) -> str:
    num = numerator.strip()
    den = denominator.strip()
    if _is_simple_term(num) and _is_simple_term(den):
        return f"{num}/{den}"
    return f"({num})/({den})"


def _format_sqrt(body: str, degree: str) -> str:
    inner = body.strip()
    prefix = _to_script(degree, superscript=True) if degree else ""
    if _is_simple_term(inner):
        return f"{prefix}√{inner}"
    return f"{prefix}√({inner})"
