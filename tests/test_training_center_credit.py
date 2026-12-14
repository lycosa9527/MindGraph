"""Watch credit follows the wall clock. A jump ahead does not become hours."""

from services.features.training_center.credit import (
    HEARTBEAT_MS,
    WatchClock,
    apply_beat,
    lesson_complete,
    required_ms,
)

_DURATION = 60_000


def _fresh() -> WatchClock:
    return WatchClock(0, 0, 0, None, "")


def test_first_beat_anchors_without_credit() -> None:
    """The opening heartbeat records the tab and does not add hours."""
    decision = apply_beat(_fresh(), 1_000, "tab-aaaa", 0, _DURATION)
    assert decision.accepted is True
    assert decision.clock.credited_ms == 0
    assert decision.clock.session_id == "tab-aaaa"
    assert decision.snap_to_ms is None


def test_continuous_playback_is_credited() -> None:
    """Time that moves with the wall clock is credited."""
    start = apply_beat(_fresh(), 0, "tab-aaaa", 0, _DURATION)
    decision = apply_beat(start.clock, HEARTBEAT_MS, "tab-aaaa", HEARTBEAT_MS, _DURATION)
    assert decision.snap_to_ms is None
    assert decision.clock.credited_ms == HEARTBEAT_MS
    assert decision.clock.max_position_ms == HEARTBEAT_MS


def test_jump_ahead_snaps_and_adds_no_hours() -> None:
    """A playhead that leaps forward is sent back and earns nothing."""
    start = apply_beat(_fresh(), 0, "tab-aaaa", 0, _DURATION)
    decision = apply_beat(start.clock, 1_000, "tab-aaaa", 50_000, _DURATION)
    assert decision.snap_to_ms == 0
    assert decision.clock.credited_ms == 0
    assert decision.clock.max_position_ms == 0


def test_fast_rate_is_not_extra_credit() -> None:
    """Moving further than the wall clock allows is treated as a jump."""
    start = apply_beat(_fresh(), 0, "tab-aaaa", 0, _DURATION)
    decision = apply_beat(start.clock, HEARTBEAT_MS, "tab-aaaa", HEARTBEAT_MS * 2, _DURATION)
    assert decision.snap_to_ms == 0
    assert decision.clock.credited_ms == 0


def test_pause_does_not_let_a_later_jump_count() -> None:
    """A long gap cannot be used to skip to the end."""
    start = apply_beat(_fresh(), 0, "tab-aaaa", 0, _DURATION)
    played = apply_beat(start.clock, HEARTBEAT_MS, "tab-aaaa", HEARTBEAT_MS, _DURATION)
    decision = apply_beat(played.clock, HEARTBEAT_MS + 120_000, "tab-aaaa", 50_000, _DURATION)
    assert decision.snap_to_ms == HEARTBEAT_MS
    assert decision.clock.credited_ms == HEARTBEAT_MS
    assert decision.clock.max_position_ms == HEARTBEAT_MS


def test_seek_back_inside_the_watched_range_adds_nothing() -> None:
    """Reviewing an earlier moment does not add hours or shrink the watched range."""
    start = apply_beat(_fresh(), 0, "tab-aaaa", 0, _DURATION)
    played = apply_beat(start.clock, HEARTBEAT_MS, "tab-aaaa", HEARTBEAT_MS, _DURATION)
    decision = apply_beat(played.clock, HEARTBEAT_MS + 1_000, "tab-aaaa", 1_000, _DURATION)
    assert decision.snap_to_ms is None
    assert decision.clock.credited_ms == HEARTBEAT_MS
    assert decision.clock.last_position_ms == 1_000
    assert decision.clock.max_position_ms == HEARTBEAT_MS


def test_second_tab_is_refused_until_the_first_goes_quiet() -> None:
    """A second tab is ignored until the first one stops reporting."""
    start = apply_beat(_fresh(), 0, "tab-aaaa", 0, _DURATION)
    refused = apply_beat(start.clock, 5_000, "tab-bbbb", 0, _DURATION)
    assert refused.accepted is False
    assert refused.clock.session_id == "tab-aaaa"
    taken = apply_beat(start.clock, 30_000, "tab-bbbb", 0, _DURATION)
    assert taken.accepted is True
    assert taken.clock.session_id == "tab-bbbb"


def test_opening_in_the_middle_snaps_home() -> None:
    """Starting past the watched range is pulled back to the start."""
    decision = apply_beat(_fresh(), 0, "tab-aaaa", 40_000, _DURATION)
    assert decision.snap_to_ms == 0
    assert decision.clock.max_position_ms == 0


def test_required_share_and_completion() -> None:
    """A lesson finishes only after the required share of a known duration."""
    assert required_ms(10_000, 90) == 9_000
    assert lesson_complete(8_999, 10_000, 90) is False
    assert lesson_complete(9_000, 10_000, 90) is True
    assert lesson_complete(9_000, 0, 90) is False
