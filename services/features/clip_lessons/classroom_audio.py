"""Acoustic estimates for the review strip, not speaker identities or teaching judgments."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypedDict

import numpy as np

FRAME_MS = 32
FRAME_BYTES = 512 * 4
_WINDOW = 16  # 512 ms, aligned to Silero frames
_CONTEXT = 29  # ~15 seconds around a window


class Gap(TypedDict):
    """Unpadded source range; uncertain gaps require manual opt-in."""

    start_ms: int
    end_ms: int


@dataclass(slots=True)
class ClassroomAudio:
    """Only retain frame levels and probabilities, not classroom PCM."""

    levels: list[float] = field(default_factory=list)
    speech: list[float] = field(default_factory=list)

    def append(self, data: bytes, probabilities: list[float]) -> None:
        """Accumulate RMS energy and corresponding voice confidence in lockstep."""
        samples = np.frombuffer(data, dtype="<f4").reshape(len(probabilities), -1)
        self.levels.extend((10 * np.log10(np.maximum(np.mean(samples**2, axis=1), 1e-9))).tolist())
        self.speech.extend(probabilities)

    def classify(self, gaps: list[Gap]) -> dict[str, object]:
        """Use lesson-relative energy and variability, inspired by DART (Owens et al., 2017)."""
        levels = np.asarray(self.levels)
        speech = np.asarray(self.speech)
        voiced = levels[speech >= 0.35]
        if not voiced.size:
            return {"gaps": [], "activity": []}
        # Only quiet gaps well below typical speech are preselected. Loud activity
        # or weak speech could be a distant student, movement, or group work.
        quiet_db = min(-32.0, float(np.median(voiced)) - 10)
        ranges = []
        for gap in gaps:
            start, end = gap["start_ms"] // FRAME_MS, gap["end_ms"] // FRAME_MS
            interior = slice(start + 8, end - 8)
            uncertain = np.percentile(levels[interior], 90) > quiet_db or np.any(speech[interior] >= 0.2)
            ranges.append({**gap, "review": bool(uncertain)})
        return {"gaps": ranges, "activity": _activity(levels, speech)}


def _activity(levels: np.ndarray, speech: np.ndarray) -> list[dict[str, int | str]]:
    """Estimate sustained mixed voices vs. variable speech; retain pauses and exact tail."""
    padding = -len(levels) % _WINDOW
    windows = np.pad(levels, (0, padding), mode="edge").reshape(-1, _WINDOW).mean(axis=1)
    talking = np.pad(speech, (0, padding)).reshape(-1, _WINDOW).max(axis=1) >= 0.35
    context = np.lib.stride_tricks.sliding_window_view(np.pad(windows, _CONTEXT // 2, mode="edge"), _CONTEXT)
    spread = context.std(axis=1)
    voiced = np.lib.stride_tricks.sliding_window_view(np.pad(talking, _CONTEXT // 2, mode="edge"), _CONTEXT)
    # A loud, comparatively steady sound bed with sustained speech can indicate discussion.
    mixed = (
        (context.mean(axis=1) > np.median(windows) + 2)
        & (spread < min(4.0, float(np.median(spread))))
        & (voiced.mean(axis=1) >= 0.55)
    )
    modes = np.where(talking, np.where(mixed, "mixed", "voice"), "pause")
    # Bridge isolated half-second dropouts, never promote quiet audio into speech for cutting.
    modes[1:-1] = np.where(modes[:-2] == modes[2:], modes[:-2], modes[1:-1])
    edges = [0, *(np.flatnonzero(modes[1:] != modes[:-1]) + 1).tolist(), len(modes)]
    return [
        {
            "start_ms": start * _WINDOW * FRAME_MS,
            "end_ms": min(end * _WINDOW, len(levels)) * FRAME_MS,
            "kind": str(modes[start]),
        }
        for start, end in zip(edges, edges[1:])
    ]
