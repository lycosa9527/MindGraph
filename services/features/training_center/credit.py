"""Server clock for course video. A jump ahead does not become hours."""

from __future__ import annotations

from dataclasses import dataclass, replace

from services.features.training_center.errors import TrainingCenterError

HEARTBEAT_MS = 15_000
SLACK_MS = 3_000
CONTINUOUS_MS = 2_000
STALE_MS = 20_000
_CAP_MS = HEARTBEAT_MS + SLACK_MS
END_ROUNDING_MS = 250
PLAYBACK_RATES = (50, 75, 100, 125, 150, 175, 200)

type Ranges = tuple[tuple[int, int], ...]


def merge_ranges(ranges: Ranges, start: int, end: int) -> Ranges:
    """Union a single played interval with sorted, disjoint, half-open ranges."""
    if end <= start:
        return ranges
    merged = []
    for index, (left, right) in enumerate(ranges):
        if right < start:
            merged.append((left, right))
        elif end < left:
            return (*merged, (start, end), *ranges[index:])
        else:
            start, end = min(start, left), max(end, right)
    return (*merged, (start, end))


def first_gap(ranges: Ranges, duration_ms: int) -> int | None:
    """The earliest unplayed instant; unknown durations cannot be complete."""
    prefix = ranges[0][1] if ranges and ranges[0][0] == 0 else 0
    return None if 0 < duration_ms <= prefix else prefix


def covered_ms(ranges: Ranges, duration_ms: int) -> int:
    """Do not count a shortened lesson's archived tail against an earlier gap."""
    return sum(min(end, duration_ms) - start for start, end in ranges if start < duration_ms)


def can_replay(ranges: Ranges, position: int) -> bool:
    """Include the first gap (zero or a range end) and every watched boundary."""
    return position == 0 or any(start <= position <= end for start, end in ranges)


@dataclass(frozen=True)
class WatchClock:
    """One teacher's position in one lesson."""

    credited_ms: int
    max_position_ms: int
    last_position_ms: int
    last_beat_ms: int | None
    session_id: str
    watched_ranges: Ranges | None = None


@dataclass(frozen=True)
class BeatDecision:
    """The clock after one heartbeat, and where the player must sit if it jumped."""

    clock: WatchClock
    accepted: bool
    snap_to_ms: int | None


def required_ms(duration_ms: int, watch_percent: int) -> int:
    """How much credited time a lesson demands. A missing duration never finishes."""
    if duration_ms <= 0:
        return 0
    percent = min(100, max(1, watch_percent))
    return max(1, duration_ms * percent // 100)


def lesson_complete(credited_ms: int, duration_ms: int, watch_percent: int) -> bool:
    """True when the server has credited the required share of the lesson."""
    need = required_ms(duration_ms, watch_percent)
    return 0 < need <= credited_ms


def _bound(position_ms: int, duration_ms: int) -> int:
    position = max(0, int(position_ms))
    if duration_ms > 0:
        return min(position, duration_ms)
    return position


def _replace(
    *,
    credited_ms: int,
    max_position_ms: int,
    last_position_ms: int,
    last_beat_ms: int,
    session_id: str,
    duration_ms: int,
) -> WatchClock:
    credited = max(0, credited_ms)
    if duration_ms > 0:
        credited = min(credited, duration_ms)
    return WatchClock(
        credited_ms=credited,
        max_position_ms=max(0, max_position_ms),
        last_position_ms=max(0, last_position_ms),
        last_beat_ms=last_beat_ms,
        session_id=session_id,
    )


def _coverage_beat(
    clock: WatchClock,
    ranges: Ranges,
    position: int,
    duration: int,
    now: int,
    session_id: str,
    *,
    reanchor: bool,
    map_target_ms: int | None,
    rate_percent: int,
) -> BeatDecision:
    """A bookmark can be beyond any watched interval. Never use it as proof of earlier coverage."""
    last = clock.last_position_ms
    snap = None
    previous = clock.last_beat_ms if clock.last_beat_ms is not None else now
    if map_target_ms is not None:
        position = snap = _bound(map_target_ms, duration)
    elif reanchor or position < last:
        if not can_replay(ranges, position) and position != last:
            position = snap = last
    elif position > last:
        delta = position - last
        elapsed = (delta * 100 + rate_percent - 1) // rate_percent
        if elapsed > min(_CAP_MS, now - previous + SLACK_MS) or now <= previous:
            position = snap = last
        else:
            # Carry network jitter forward instead of awarding fresh slack with every sample.
            now = max(now, previous + elapsed)
            if 0 < duration - position <= END_ROUNDING_MS:
                position = duration
            ranges = merge_ranges(ranges, last, position)
    nxt = replace(
        clock,
        credited_ms=covered_ms(ranges, duration),
        max_position_ms=max(clock.max_position_ms, position),
        last_position_ms=position,
        last_beat_ms=max(now, previous),
        session_id=session_id,
        watched_ranges=ranges,
    )
    return BeatDecision(nxt, True, snap)


def apply_beat(
    clock: WatchClock,
    now_ms: int,
    session_id: str,
    position_ms: int,
    duration_ms: int,
    *,
    seek: bool = False,
    map_target_ms: int | None = None,
    rate_percent: int = 100,
) -> BeatDecision:
    """Credit only time that moved with the wall clock. Another live tab is ignored."""
    if rate_percent not in PLAYBACK_RATES or (clock.watched_ranges is None and rate_percent != 100):
        raise TrainingCenterError("bad_rate")
    position = _bound(position_ms, duration_ms)
    now = int(now_ms)
    takeover = bool(clock.session_id and clock.session_id != session_id)
    wall = STALE_MS + 1 if clock.last_beat_ms is None else max(0, now - clock.last_beat_ms)
    if takeover and wall < STALE_MS:
        return BeatDecision(clock, False, None)

    if clock.watched_ranges is not None:
        # A pause followed by a late release can report the same rounded media end twice.
        if not seek and clock.last_position_ms == duration_ms and 0 < duration_ms - position <= END_ROUNDING_MS:
            position = duration_ms
        return _coverage_beat(
            clock,
            clock.watched_ranges,
            min(position, duration_ms),
            duration_ms,
            now,
            session_id,
            reanchor=seek or takeover or wall > _CAP_MS,
            map_target_ms=map_target_ms,
            rate_percent=rate_percent,
        )

    if seek or takeover or wall > _CAP_MS:
        # A replay seek moves the bookmark without adding credit or extending the watched range.
        snap = None
        anchor = position
        if position > clock.max_position_ms + (0 if seek else CONTINUOUS_MS):
            anchor = clock.max_position_ms
            snap = clock.max_position_ms
        nxt = _replace(
            credited_ms=clock.credited_ms,
            max_position_ms=clock.max_position_ms,
            last_position_ms=anchor,
            last_beat_ms=now,
            session_id=session_id,
            duration_ms=duration_ms,
        )
        return BeatDecision(nxt, True, snap)

    if position > clock.last_position_ms + wall + SLACK_MS:
        nxt = _replace(
            credited_ms=clock.credited_ms,
            max_position_ms=clock.max_position_ms,
            last_position_ms=clock.max_position_ms,
            last_beat_ms=now,
            session_id=session_id,
            duration_ms=duration_ms,
        )
        return BeatDecision(nxt, True, clock.max_position_ms)

    if position + CONTINUOUS_MS < clock.last_position_ms:
        nxt = _replace(
            credited_ms=clock.credited_ms,
            max_position_ms=clock.max_position_ms,
            last_position_ms=position,
            last_beat_ms=now,
            session_id=session_id,
            duration_ms=duration_ms,
        )
        return BeatDecision(nxt, True, None)

    delta = max(0, position - clock.last_position_ms)
    credit = min(delta, wall + SLACK_MS, _CAP_MS)
    nxt = _replace(
        credited_ms=clock.credited_ms + credit,
        max_position_ms=max(clock.max_position_ms, position),
        last_position_ms=position,
        last_beat_ms=now,
        session_id=session_id,
        duration_ms=duration_ms,
    )
    return BeatDecision(nxt, True, None)
