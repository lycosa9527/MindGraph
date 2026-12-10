"""Known certification failures. The code is safe to return to the client."""

from __future__ import annotations


class CertError(Exception):
    """A known certification failure. ``code`` is safe to show the client."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)
