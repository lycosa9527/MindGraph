"""Public certificate numbers.

The body is random, not a counter, so the next teacher's number cannot be
guessed from this one. A check character catches a mistyped number before a
database lookup. Revoked numbers stay in the table and still resolve.
"""

from __future__ import annotations

import secrets

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_BODY_LENGTH = 8


def _check_character(body: str) -> str:
    total = sum(ALPHABET.index(char) for char in body)
    return ALPHABET[total % len(ALPHABET)]


def make_certificate_number() -> str:
    """Return a number shaped MG-T-XXXX-XXXXX (8 body chars plus a check)."""
    body = "".join(secrets.choice(ALPHABET) for _ in range(_BODY_LENGTH))
    raw = body + _check_character(body)
    return f"MG-T-{raw[:4]}-{raw[4:]}"


def parse_certificate_number(value: str) -> str | None:
    """Normalize a candidate number, or None when the check character fails."""
    text = "".join(value.upper().split())
    if text.startswith("MG-T-"):
        text = text[len("MG-T-") :]
    elif text.startswith("MGT"):
        text = text[3:]
    compact = "".join(char for char in text if char in ALPHABET)
    if len(compact) != _BODY_LENGTH + 1:
        return None
    body, check = compact[:_BODY_LENGTH], compact[_BODY_LENGTH]
    if check != _check_character(body):
        return None
    raw = body + check
    return f"MG-T-{raw[:4]}-{raw[4:]}"
