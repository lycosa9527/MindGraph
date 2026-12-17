"""Watch credit follows the wall clock. A jump ahead does not become hours."""

from services.features.training_center.credit import (
    HEARTBEAT_MS,
    STALE_MS,
    WatchClock,
    apply_beat,
    first_gap,
    lesson_complete,
    merge_ranges,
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


def test_selected_speed_changes_elapsed_time_not_unique_coverage() -> None:
    """Watch a lesson at two speeds; replay and an oversized jump still earn no credit."""
    start = WatchClock(0, 0, 0, 0, "a", ())
    fast = apply_beat(start, 15_000, "a", 30_000, _DURATION, rate_percent=200)
    assert fast.clock.credited_ms == 30_000 and fast.clock.last_beat_ms == 15_000
    slow = apply_beat(fast.clock, 25_000, "a", 35_000, _DURATION, rate_percent=50)
    assert slow.clock.watched_ranges == ((0, 35_000),)
    jump = apply_beat(slow.clock, 26_000, "a", 55_000, _DURATION, rate_percent=200)
    assert jump.snap_to_ms == 35_000 and jump.clock.credited_ms == 35_000
    replay = apply_beat(jump.clock, 27_000, "a", 0, _DURATION, seek=True)
    assert apply_beat(replay.clock, 37_000, "a", 20_000, _DURATION, rate_percent=200).clock.credited_ms == 35_000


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


def test_replay_seek_moves_only_the_bookmark() -> None:
    """Chapter jumps after a rewind land precisely, without counting skipped time."""
    clock = WatchClock(30_000, 30_000, 1_000, 0, "tab-aaaa")
    chapter = apply_beat(clock, 1_000, "tab-aaaa", 23_000, _DURATION, seek=True)
    assert chapter.snap_to_ms is None
    assert chapter.clock.last_position_ms == 23_000
    assert chapter.clock.credited_ms == chapter.clock.max_position_ms == 30_000
    short = apply_beat(chapter.clock, 2_000, "tab-aaaa", 24_000, _DURATION, seek=True)
    assert short.clock.credited_ms == 30_000
    blocked = apply_beat(short.clock, 3_000, "tab-aaaa", 31_000, _DURATION, seek=True)
    assert blocked.snap_to_ms == 30_000
    assert blocked.clock.credited_ms == blocked.clock.max_position_ms == 30_000
    assert not apply_beat(clock, 1_000, "tab-bbbb", 0, _DURATION, seek=True).accepted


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


def test_map_anchors_are_not_sequential_frontiers() -> None:
    """Allow a trusted jump but reject a scrub into the gap, in either direction."""
    clock = WatchClock(5_000, 5_000, 5_000, 0, "a", ((0, 5_000),))
    held = apply_beat(clock, 1_000, "b", 0, _DURATION, seek=True, map_target_ms=40_000)
    assert not held.accepted and held.clock == clock
    jump = apply_beat(clock, STALE_MS, "b", 0, _DURATION, seek=True, map_target_ms=40_000)
    assert jump.snap_to_ms == jump.clock.last_position_ms == jump.clock.max_position_ms == 40_000
    assert jump.clock.credited_ms == 5_000 and jump.clock.watched_ranges == ((0, 5_000),)
    for seek in (False, True):
        for target in (6_000, 20_000, 55_000):
            blocked = apply_beat(jump.clock, STALE_MS + 500, "b", target, _DURATION, seek=seek)
            assert blocked.snap_to_ms == 40_000 and blocked.clock.credited_ms == 5_000
    played = apply_beat(jump.clock, STALE_MS + 5_000, "b", 45_000, _DURATION)
    assert played.clock.watched_ranges == ((0, 5_000), (40_000, 45_000))
    for target in (0, 5_000, 40_000, 43_000, 45_000):
        replay = apply_beat(played.clock, STALE_MS + 6_000, "b", target, _DURATION, seek=True)
        assert replay.snap_to_ms is None and replay.clock.last_position_ms == target
        assert replay.clock.credited_ms == 10_000
    back = apply_beat(played.clock, STALE_MS + 6_000, "b", 0, _DURATION, seek=True, map_target_ms=0)
    assert back.snap_to_ms == 0 and back.clock.credited_ms == 10_000


def test_buffering_and_overlapping_playback() -> None:
    """An idle heartbeat, a stale sample and repeated viewing cannot fill a gap."""
    clock = WatchClock(20_000, 35_000, 10_000, 0, "a", ((0, 10_000), (25_000, 35_000)))
    idle = apply_beat(clock, 15_000, "a", 10_000, _DURATION)
    assert idle.clock.credited_ms == 20_000
    stale = apply_beat(idle.clock, 45_000, "a", 19_000, _DURATION)
    assert stale.snap_to_ms == 10_000 and stale.clock.credited_ms == 20_000
    leap = apply_beat(stale.clock, 46_000, "a", 25_000, _DURATION)
    assert leap.snap_to_ms == 10_000 and leap.clock.credited_ms == 20_000
    replay = apply_beat(leap.clock, 47_000, "a", 25_000, _DURATION, seek=True)
    watched = apply_beat(replay.clock, 59_000, "a", 37_000, _DURATION)
    assert watched.clock.watched_ranges == ((0, 10_000), (25_000, 37_000))
    assert watched.clock.credited_ms == 22_000


def test_range_union_keeps_even_small_internal_gaps() -> None:
    """Only the media end may be rounded, not skipped material inside the lesson."""
    ranges = merge_ranges(((2, 10), (15, 20), (22, 24), (26, 30)), 9, 25)
    assert ranges == ((2, 25), (26, 30))
    assert first_gap(ranges, 30) == 0
    ranges = merge_ranges(ranges, 0, 2)
    assert first_gap(ranges, 30) == 25
    assert first_gap(merge_ranges(ranges, 25, 26), 30) is None
    clock = WatchClock(55_000, 55_000, 55_000, 0, "a", ((0, 55_000),))
    jump = apply_beat(clock, 5_000, "a", 59_990, _DURATION, seek=True, map_target_ms=59_990)
    assert jump.clock.credited_ms == 55_000
    ended = apply_beat(clock, 5_000, "a", 59_990, _DURATION)
    assert ended.clock.credited_ms == _DURATION
