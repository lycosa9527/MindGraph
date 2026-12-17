"""One lesson's effective watch rule for playback, the catalog and certificates."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from models.domain.training_center import DEFAULT_WATCH_PERCENT, TrainingCenterWatch
from services.features.training_center.credit import (
    Ranges,
    WatchClock,
    covered_ms,
    first_gap,
    lesson_complete,
    required_ms,
)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@dataclass(frozen=True)
class LessonRequirement:
    """Shared video lessons require distinct coverage and a submitted lesson quiz."""

    duration_ms: int
    watch_percent: int
    unique_coverage: bool

    @classmethod
    def from_fields(cls, fields: dict[str, Any], watch_percent: int = DEFAULT_WATCH_PERCENT) -> "LessonRequirement":
        """Only legacy VOD courses still use the configurable watch-only rule."""
        return cls(fields["duration_ms"], watch_percent, fields["quiz_required"])

    @property
    def need(self) -> int:
        """Required time for both completion and PDF hours."""
        if self.unique_coverage:
            # A fractional millisecond must not let a learner finish below 95%.
            return (self.duration_ms * DEFAULT_WATCH_PERCENT + 99) // 100
        return required_ms(self.duration_ms, self.watch_percent)

    def _ranges(self, row: TrainingCenterWatch) -> Ranges:
        if row.watched_ranges is not None:
            return tuple((start, end) for start, end in row.watched_ranges)
        # Revision 0201 already converted historical completions. A NULL interval
        # set is not evidence of watching to the new threshold.
        prefix = min(row.credited_ms, row.max_position_ms, self.duration_ms)
        return ((0, prefix),) if prefix > 0 else ()

    def clock(self, row: TrainingCenterWatch | None) -> WatchClock:
        """Load coverage independently of the bookmark, preserving any temporarily shortened tail."""
        if row is None:
            return WatchClock(0, 0, 0, None, "", () if self.unique_coverage else None)
        ranges = self._ranges(row) if self.unique_coverage else None
        maximum = row.max_position_ms
        position = row.last_position_ms
        credited = row.credited_ms
        if ranges is not None:
            credited = covered_ms(ranges, self.duration_ms)
            maximum = max(maximum, ranges[-1][1] if ranges else 0)
            position = min(position, maximum, self.duration_ms)
            if row.watched_ranges is None:
                position = min(position, credited)
        beat = None if row.last_beat_at is None else int(_utc(row.last_beat_at).timestamp() * 1000)
        return WatchClock(credited, maximum, position, beat, row.session_id, ranges)

    def video_complete(self, clock: WatchClock) -> bool:
        """Watching enough unlocks the questions, not the course credit."""
        if not self.unique_coverage:
            return lesson_complete(clock.credited_ms, self.duration_ms, self.watch_percent)
        return 0 < self.need <= clock.credited_ms

    def complete(self, row: TrainingCenterWatch | None) -> bool:
        """A score of zero is still a finished quiz."""
        return self.video_complete(self.clock(row)) and self.quiz_satisfied(row)

    def quiz_satisfied(self, row: TrainingCenterWatch | None) -> bool:
        """Only the server records a score, once all questions have been answered."""
        return not self.unique_coverage or (row is not None and row.quiz_score is not None)

    def payload(self, row: TrainingCenterWatch | None) -> dict[str, Any]:
        """Expose only the current duration. After ending with gaps, resume at the first one."""
        clock = self.clock(row)
        activity = None if row is None else row.last_activity_at
        resume = min(clock.last_position_ms, clock.max_position_ms)
        if self.duration_ms > 0:
            resume = min(resume, self.duration_ms)
        video_complete = self.video_complete(clock)
        attempt = row.quiz_attempt if row else None
        body: dict[str, Any] = {
            "credited_ms": clock.credited_ms,
            "max_position_ms": clock.max_position_ms,
            "resume_ms": max(0, resume),
            "last_activity_at": None if activity is None else _utc(activity).isoformat(),
            "required_ms": self.need,
            "video_complete": video_complete,
            "quiz_required": self.unique_coverage,
            "quiz_answered": len(attempt["answers"]) if attempt else 0,
            "quiz_score": row.quiz_score if row else None,
            "complete": video_complete and self.quiz_satisfied(row),
        }
        if clock.watched_ranges is not None:
            gap = first_gap(clock.watched_ranges, self.duration_ms)
            body["watched_ranges"] = [
                [start, min(end, self.duration_ms)] for start, end in clock.watched_ranges if start < self.duration_ms
            ]
            body["first_gap_ms"] = gap
            if not video_complete and gap is not None and resume >= self.duration_ms:
                body["resume_ms"] = gap
        return body
