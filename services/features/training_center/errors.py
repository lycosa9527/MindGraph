"""Training-center failures the route layer turns into HTTP status codes."""

from __future__ import annotations


class TrainingCenterError(Exception):
    """A rejected catalog edit, playback, or certificate download."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
