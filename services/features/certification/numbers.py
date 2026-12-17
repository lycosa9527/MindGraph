"""Public certificate numbers.

The body is random, not a counter, so the next teacher's number cannot be
guessed from this one. A check character catches a mistyped number before a
database lookup. Revoked numbers stay in the table and still resolve.
"""

from __future__ import annotations

import re
import secrets

from models.domain.training_center import DEFAULT_SERIAL_PREFIX

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_BODY_LENGTH = 12
_LEGACY_BODY_LENGTH = 8
_SUFFIX_LENGTHS = (_BODY_LENGTH + 1, _LEGACY_BODY_LENGTH + 1)
PREFIX_PATTERN = r"^[A-Z](?:[A-Z0-9]|-[A-Z0-9])+$"


def _check_character(body: str) -> str:
    total = sum(ALPHABET.index(char) for char in body)
    return ALPHABET[total % len(ALPHABET)]


def _format_number(prefix: str, body: str) -> str:
    groups = "-".join(body[i : i + 4] for i in range(0, len(body), 4))
    return f"{prefix}-{groups}{_check_character(body)}"


def make_certificate_number(prefix: str = DEFAULT_SERIAL_PREFIX) -> str:
    """Use the configured prefix, twelve random characters and a check character."""
    if len(prefix) > 8 or not re.fullmatch(PREFIX_PATTERN, prefix):
        raise ValueError("Invalid certificate prefix")
    body = "".join(secrets.choice(ALPHABET) for _ in range(_BODY_LENGTH))
    return _format_number(prefix, body)


def _valid_suffix(raw: str) -> bool:
    return (
        len(raw) in _SUFFIX_LENGTHS and all(char in ALPHABET for char in raw) and raw[-1] == _check_character(raw[:-1])
    )


def parse_certificate_number(value: str) -> str | None:
    """Verify both issue formats independently of the current prefix setting."""
    text = "".join(value.upper().split())
    # A legacy prefix like MS-2026 can look like MS plus a new four-character
    # group. Check each possible prefix boundary, keeping the printed prefix intact.
    for index, char in enumerate(text[:9]):
        if char != "-" or not re.fullmatch(PREFIX_PATTERN, text[:index]):
            continue
        raw = text[index + 1 :].replace("-", "")
        if _valid_suffix(raw):
            return _format_number(text[:index], raw[:-1])

    # The default series also accepts the bare suffix or compact MGT form.
    compact = text.replace("-", "")
    if len(compact) not in _SUFFIX_LENGTHS:
        compact = compact.removeprefix("MGT")
    if _valid_suffix(compact):
        return _format_number(DEFAULT_SERIAL_PREFIX, compact[:-1])
    return None
