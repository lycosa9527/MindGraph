"""Server clock for course video. A jump ahead does not become hours."""

from __future__ import annotations

from dataclasses import dataclass

HEARTBEAT_MS = 15_000
SLACK_MS = 3_000
CONTINUOUS_MS = 2_000
STALE_MS = 20_000
_CAP_MS = HEARTBEAT_MS + SLACK_MS


@dataclass(frozen=True)
class WatchClock:
    """One teacher's position in one lesson."""

    credited_ms: int
    max_position_ms: int
    last_position_ms: int
    last_beat_ms: int | None
    session_id: str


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


def apply_beat(
    clock: WatchClock,
    now_ms: int,
    session_id: str,
    position_ms: int,
    duration_ms: int,
) -> BeatDecision:
    """Credit only time that moved with the wall clock. Another live tab is ignored."""
    position = _bound(position_ms, duration_ms)
    now = int(now_ms)
    if clock.session_id and clock.session_id != session_id:
        age = STALE_MS + 1 if clock.last_beat_ms is None else now - clock.last_beat_ms
        if age < STALE_MS:
            return BeatDecision(clock, False, None)
        snap = None
        anchor = position
        if position > clock.max_position_ms + CONTINUOUS_MS:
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

    if clock.last_beat_ms is None:
        snap = None
        anchor = position
        if position > clock.max_position_ms + CONTINUOUS_MS:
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

    wall = max(0, now - clock.last_beat_ms)
    if wall > _CAP_MS:
        snap = None
        anchor = position
        if position > clock.max_position_ms + CONTINUOUS_MS:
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
